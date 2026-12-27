"""The gate between the model's reply and the data: an item that the PDF text layer does not prove is dropped.

Nothing here corrects an item. A drop has a reason code (REASONS) and a short detail.

The quote
    It only finds the place, and it needs text beside the numbers. It is looked for in the text layer of the item's
    page, never in `model_text`, with normalize() of src/extraction/validate.py: case, white space, hyphens and dashes
    are ignored, a word is not.
    With the vision reader, table pipes, `*`, `_` and separator rows of markdown are also ignored in the quote.
    The span found is copied from the text layer. It is the quote of the record, and the numbers are read from it.
    A match that starts or ends inside a number is no match. With several good matches the first one is used; they
    must all give the same unit. An equal item takes the next match and is occurrence 2; with no next match it is
    a duplicate.

The numbers (read_numbers)
    A number is a whole run of digits, dots and commas, read by schemas.parse_number, with its sign from the
    parentheses or the minus sign around it on the page. Never a number: a part of a date ("mai-37"); the number of
    a note or a law ("Nota 15", "Lei 12.431", "Loan 4.131"); a part of a code or a word (so a footnote mark stuck to
    a number makes it unreadable, or is not read when it is stuck to a word); a run broken by a space ("3. 733.660");
    4 digits from 1990 to 2200 without a dot, which are a year ("2.027" is an amount); 4 or more digits without a dot
    on a page that prints dots; a count of years, months or instalments.
    An amount is also not a percentage, not a rate, not a ratio ("4,5x") and not in another currency. A dash is no
    amount: an empty cell is not a fact. A printed 0 is one.
    1 printed number serves 1 debt line or 1 bucket only. When 2 different items of a reply claim it, both go.

The unit
    The nearest printed unit counts: the word after the number ("R$ 500 milhões"), else what the page declares ("em
    milhares de reais", "arredondados para o milhar mais próximo"), else what the other pages declare. An item that
    says another unit is dropped, and so is one that claims the printed unit and does not copy its words. 2 declared
    units on the page: the unit is not known. An item that says not_stated gets the declared unit when all pages
    declare the same one; its unit_basis is "inferred", because code and not the item ties the words to the amount.
    When no page prints a unit, the filed debt can show it, also as "inferred", for an item that says not_stated or
    whose words prove nothing. The factor is the one that puts the sum of at least 3 such amounts between 0.5 and 2
    times the filed debt. The bounds are wide because filed debt holds leases for some companies and a schedule can
    hold interest. The debt lines and each schedule are tried apart, and all that give a factor must give the same one.
    A declared unit that this test contradicts is not known.
    With no known unit a debt line keeps null amounts, and a bucket or a limit in reais is dropped.

The other fields
    Indexer: a quote that names exactly 1 indexer decides. With none or several, nothing is checked. A debt in foreign
    currency may print "pré-fixado" or a CDI. A debt in reais may print the CDI that it pays after the swap, when the
    line also prints the swap or "PRÉ". OTHER may stand for "PRE/IPCA", and for "Certificado de Depósito
    Interbancário - CDI" with no other indexer. OTHER_FX with no currency may stand for a "cesta de moedas".
    Rate: written only when the quote prints it as 1 piece; else it is null, with a warning. The amount stays.
    Period: a column heading that the page breaks over 2 lines ("Até Entre 1 e" over "1 ano 2 anos") is a label when
    the 2 lines have equally many parts. Then the line needs 1 cell for each column, and the amount must be in the cell
    of its period (PageText.broken_headings).
    Table: a line below a heading whose nearest balance date is only a date before the reference date is dropped.
    Comparator: the nearest direction words before the limit decide, with their negation, in the quote or, when it
    has none, just above it. They must be there, and must not say the other direction. Words do not tell < from <=
    ("menor que" may come as <=), a printed sign does. "Caso ... superior a" tells a breach: it proves no direction and
    refuses none.
    A limit with no such word is kept with "not_stated", which must be true: a direction word or sign that the page
    prints for the limit refuses it. A word such as "limite" must show that the number is the limit.
    Limit and level: "4.75" is read as 4,75 only here, and only when the page prints "x" or "%" after it.

A retry
    check() takes the replies in order. What passed in the first reply stays, whatever the second one says: an
    item of the second reply is only added when it uses numbers that no kept item uses.

What this check cannot see: a number of the right row but of the wrong column (parent company, prior year, another
period), a row that is no debt, a wrong indexer when the quote names none or several, a wrong lender (only a warning
when no page names it), a wrong metric or compliance status, a footnote mark stuck after a decimal ("4,51" for 4,5
and note 1).
"""
from __future__ import annotations

import re
import unicodedata
from bisect import bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import Decimal
from functools import cached_property
from typing import Any, Iterable, Optional

from pydantic import ValidationError

from src.extraction.validate import IGNORED, normalize
from src.extraction_v2.readers import Page
from src.extraction_v2.schemas import (
    MINUS_SIGNS, POINT_LEVEL, UNIT_FACTORS, Extraction, has_point, parse_level, parse_number,
)
from src.warehouse.periods import calendar_years
from src.warehouse.records import EXACT, CovenantRecord, DebtLineRecord, FactRecord, MaturityBucketRecord

# Raise it when a change of this file can change what is kept.
CHECK_VERSION = "3"

MIN_TEXT_CHARS = 2  # letters or digits of the quote beside the numbers of the item, such as "XP" or "2032"
MAX_QUOTE_CHARS = 500  # normalized. The instructions ask for 300 characters; a longer span proves less
INFER_BOUNDS = (Decimal("0.5"), Decimal(2))
INFER_MIN_AMOUNTS = 3
MAX_SHARE_OF_FILED_DEBT = 3  # 1 item above this many times the whole filed debt has a wrong unit

TABLES = {"debt_line": DebtLineRecord, "maturity_bucket": MaturityBucketRecord, "covenant": CovenantRecord}
LISTS = {"debt_line": "debt_lines", "maturity_bucket": "maturity_buckets", "covenant": "covenants"}

# Reason code -> can a second reading by the model fix it? Only these go back to the model.
REASONS = {
    "page_not_read": True,  # the page number is not 1 of the pages given
    "quote_too_short": True,  # nothing beside the numbers of the item
    "quote_too_long": True,
    "quote_not_on_page": True,
    "quote_cuts_number": True,
    "quote_ambiguous": True,  # the quote is on the page several times, with different units
    "no_amount": False,  # a bucket without an amount
    "too_many_amounts": True,
    "parent_company_line": True,  # the line itself, or its broken heading, starts with "Controladora"
    "amount_is_a_dash": False,
    "amount_not_a_number": True,
    "amount_not_in_quote": True,
    "not_an_amount": True,  # it is in the quote as a year, a percentage, another currency and so on
    "sign_mismatch": True,  # the page prints the number with the other sign
    "negative_amount": False,
    "amounts_overlap": True,  # 1 of the 2 amounts is a total that holds the other
    "number_already_used": True,
    "duplicate": False,
    "unit_conflict": True,  # the page prints another unit
    "unit_not_copied": True,  # the page prints the unit and the item does not prove it
    "unit_unknown": False,
    "amount_above_filed_debt": False,
    "indexer_mismatch": True,  # the quote names 1 indexer, and the item gives another one
    "name_number_not_on_page": True,  # a digit of the lender, instrument or metric name is not on the page
    "label_not_on_page": True,
    "label_mismatch": True,  # the amount belongs to another period, or the label to another table
    "label_years_mismatch": True,
    "label_months_mismatch": True,
    "no_first_year": False,
    "period_before_reference": True,
    "prior_year_table": True,  # the headings above the line give only a balance date before the reference date
    "period_given_twice": True,
    "column_order": True,  # periods and amounts of 1 table line do not run in the same order
    "comparator_not_stated": True,  # no word or sign of the page gives the direction
    "comparator_mismatch": True,  # the words or the sign of the page give the other direction, or one for not_stated
    "limit_not_stated": True,  # the item gives no direction, and no word shows that the number is the limit
    "limit_and_level_swapped": True,
    "threshold_not_a_number": True,
    "threshold_not_in_quote": True,
    "level_not_a_number": True,
    "level_not_in_quote": True,
    "level_unit_mismatch": True,  # the number is printed as a percentage, a ratio or an amount, not as the item says
    "contract": True,  # the record contract refuses the item, for example indexer USD with currency BRL
}


class Rejected(Exception):
    def __init__(self, reason: str, detail: str = "") -> None:
        assert reason in REASONS, reason
        super().__init__(f"{reason}: {detail}")
        self.reason, self.detail = reason, detail[:300]


@dataclass(frozen=True)
class Drop:
    table: str
    attempt: int  # 1 for the first reply, 2 for the retry
    index: int  # position of the item in its list of that reply
    reason: str
    detail: str
    item: dict[str, Any]


@dataclass
class CheckResult:
    records: dict[str, list[FactRecord]] = field(default_factory=lambda: {table: [] for table in TABLES})
    drops: list[Drop] = field(default_factory=list)
    warnings: list[tuple[str, str]] = field(default_factory=list)  # code, detail
    repeated: int = 0  # items of the retry that the first reply already gave
    inferred_factor: Optional[int] = None

    def fixable(self, attempt: int) -> list[Drop]:
        return [drop for drop in self.drops if drop.attempt == attempt and REASONS[drop.reason]]


# --- the text layer of 1 page ----------------------------------------------------------------

_RUN = re.compile(r"[0-9]+(?:[.,][0-9]+)*")
_SPACE = "[ \t\u00a0]"
_UNIT_WORD = r"(mil(?:hares)?|milh(?:[aã]o|[oõ]es)|bilh(?:[aã]o|[oõ]es))\b"
_UNIT_AFTER = re.compile(rf"(?:\s*(?:,|/|e|a|ou)\s*(?:r\$\s*)?[0-9][0-9.,]*)*\s*{_UNIT_WORD}", re.I)
_BROKEN_BEFORE = re.compile(rf"[0-9][.,]{_SPACE}+$")
_BROKEN_AFTER = re.compile(rf"(?:\.{_SPACE}+[0-9]{{3}}|,{_SPACE}+[0-9]{{1,2}})(?![0-9])")
_PERCENT_AFTER = re.compile(rf"{_SPACE}*%")
_RATE_AFTER = re.compile(rf"{_SPACE}*(?:a\.\s?[am]\b|p\.\s?p\b)", re.I)
_COUNT_AFTER = re.compile(
    r"\s*(?:\([^()\n]{1,20}\)\s*)?(?:anos?|m[eê]s(?:es)?|dias?|trimestres?|semestres?|exerc[íi]cios?|parcelas?)\b", re.I
)
_FOREIGN_BEFORE = re.compile(r"(?:(?<![Rr])\$|\b(?:USD|EUR|JPY|GBP|CHF|CNY)|[€£¥])\s*$")
_FOREIGN_AFTER = re.compile(rf"\s*(?:{_UNIT_WORD}\s+(?:de\s+)?)?(?:d[óo]lar(?:es)?|euros?|ienes?|libras?)\b", re.I)
_REAIS_BEFORE = re.compile(r"R\$\s*\(?\s*$", re.I)
_OPEN_BEFORE = re.compile(r"\(\s*(?:R\$\s*)?$", re.I)
_MINUS_BEFORE = re.compile(rf"(?:^|[\s(])[{re.escape(MINUS_SIGNS)}]$")
_CLOSE_AFTER = re.compile(r"\s*%?\s*\)")
_RATIO_AFTER = re.compile(rf"{_SPACE}?[xX](?![A-Za-z])")
_GROUPED = re.compile(r"[0-9]\.[0-9]{3}(?![0-9])")
_WORD_BREAK = re.compile("[\ufffe\u00ad]\\s*")

_MONTHS = "janeiro|fevereiro|março|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro"
_YEAR = re.compile(r"(?<![0-9.,/])(?:199|20[0-9]|21[0-9])[0-9](?![0-9]|[.,/][0-9])")
_ANY_YEAR = re.compile(r"(?<![0-9])(?:199|20[0-9])[0-9](?![0-9])")
_PARENT_LINE = re.compile(r"\W*controladora\b(?!\s*(?:e|/)\s*consolidado)", re.I)
_DATE_BEFORE = re.compile(rf"(?:{_MONTHS})(?:\s+de)?\s+$", re.I)
_NUMBER_WORDS = {
    word: value for value, words in enumerate(
        ("um uma", "dois duas", "três tres", "quatro", "cinco", "seis", "sete", "oito", "nove", "dez", "onze", "doze"), 1
    ) for word in words.split()
}
_COUNT = rf"(?:[0-9]+|{'|'.join(_NUMBER_WORDS)})"
_DISTANCE = re.compile(rf"\b{_COUNT}\s*(?:(?:a|e|at[ée]|-|\u2013)\s*{_COUNT}\s*)?(?:anos?|m[eê]s(?:es)?)\b", re.I)
# The first part of a column heading that breaks before its distance: "Até", "Entre um e", "Acima de"
_OPENING = re.compile(
    r"(?:(?:acima|mais|menos|depois|superior)\s+(?:de|que|a)|at[ée]|entre|ap[óo]s|de)\b"
    rf"(?:\s+{_COUNT}\s+(?:a|e|at[ée])\b)?", re.I)
_CELL = re.compile(rf"\(?[{re.escape(MINUS_SIGNS)}]?[0-9][0-9.,]*\)?|[{re.escape(MINUS_SIGNS)}]")


_DATE_PART = re.compile(r"\b(?:jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)\.?[\s\u2013-]?[0-9]{2}$", re.I)
_DAY_AFTER = re.compile(rf"\s+de\s+(?:{_MONTHS})\b", re.I)
# "Nota 15", "Lei 12.431", and the loans under Lei 4.131 that tables call "Loan 4.131"
_REFERENCE = re.compile(r"\b(?:notas?\s+(?:explicativas?\s+)?[0-9]{1,2}|(?:lei|resolu[çc][ãa]o)\s+(?:n\S{0,2}\s*)?[0-9.]+|loan\s+4\.?131)$", re.I)


def _unit_of_word(word: str) -> str:
    word = word.casefold()
    if word.startswith("b"):
        return "billion"
    return "million" if word.startswith("milh") and not word.startswith("milhar") else "thousand"


@dataclass(frozen=True)
class Number:
    """1 number of a page. `fault` says why it is no value at all."""

    start: int
    end: int
    raw: str
    value: Optional[Decimal]
    fault: Optional[str]
    percent: bool
    rate: bool
    ratio: bool
    foreign: bool
    in_reais: bool
    unit: Optional[str]  # the unit word right after it
    point: Optional[Decimal]  # 4.75 for "4.75x" or "4.75%", which has no `value`: only a covenant may use it

    def not_an_amount(self) -> Optional[str]:
        kinds = ((self.fault, self.fault), (self.percent, "a percentage"), (self.rate, "a rate"),
                 (self.ratio, "a ratio"), (self.foreign, "an amount in another currency"))
        return next((name for found, name in kinds if found), None)


def _fault(text: str, start: int, end: int, raw: str, dotted: bool) -> Optional[str]:
    before, after = text[max(0, start - 8):start], text[end:end + 30]
    glued = "\ufffe\u00ad"
    if before and not before.endswith("..") and (before[-1].isalnum() or before[-1] in "ªº°/.," + glued or (before[-1] in MINUS_SIGNS and before[-2:-1].isdigit())):
        return "a part of a date, a code or a word"
    if after and (after[0] in "ªº°/" + glued or (after[0].isalpha() and not _RATIO_AFTER.match(after))
                  or (after[0] in MINUS_SIGNS and after[1:2].isdigit())):
        return "a part of a date, a code or a word"
    if _DATE_PART.search(text[max(0, start - 6):end]) or _DAY_AFTER.match(after):
        return "a part of a date"
    if _REFERENCE.search(text[max(0, start - 24):end]):
        return "the number of a note or a law"
    if _BROKEN_BEFORE.search(before) or _BROKEN_AFTER.match(after):
        return "a part of a number that a space breaks"
    if re.fullmatch("[0-9]{4}", raw) and 1990 <= int(raw) <= 2200:
        return "a year"
    if dotted and re.match("[0-9]{4}", raw):
        return "a run of digits without the dots of this page"
    if "." not in raw and _COUNT_AFTER.match(after):
        return "a count of periods"
    return None


def read_numbers(text: str) -> list[Number]:
    """Every run of digits of a page, with what the characters around it say about it."""
    dotted, numbers = bool(_GROUPED.search(text)), []
    for run in _RUN.finditer(text):
        start, end, raw = run.start(), run.end(), run[0]
        before, after = text[max(0, start - 14):start], _WORD_BREAK.sub("", text[end:end + 80])
        fault, value, point = _fault(text, start, end, raw, dotted), None, None
        ratio, percent = bool(_RATIO_AFTER.match(after)), bool(_PERCENT_AFTER.match(after))
        try:
            value = parse_number(raw)
        except ValueError:
            point = Decimal(raw) if POINT_LEVEL.fullmatch(raw) and not fault and (ratio or percent) else None
            fault = fault or "not a clear number in Brazilian format"
        negative = bool(_MINUS_BEFORE.search(before) or (_OPEN_BEFORE.search(before) and _CLOSE_AFTER.match(after)))
        unit = _UNIT_AFTER.match(after)
        numbers.append(Number(
            start=start, end=end, raw=raw, value=-value if negative and value else value, fault=fault,
            percent=percent, rate=bool(_RATE_AFTER.match(after)), ratio=ratio,
            foreign=bool(_FOREIGN_BEFORE.search(before) or _FOREIGN_AFTER.match(after)),
            in_reais=bool(_REAIS_BEFORE.search(before)), unit=_unit_of_word(unit[1]) if unit else None,
            point=None if negative else point,
        ))
    return numbers


_REAIS = r"(?:reais\b|r\$)"
_DECLARED = (
    re.compile(rf"(?<![0-9] ){_UNIT_WORD} (?:de )?{_REAIS}", re.I),  # em milhares de reais
    re.compile(rf"r\$ ?/? ?\(?(?:em )?{_UNIT_WORD}", re.I),  # R$ mil
    re.compile(r"\barredondad[oa]s? para o (milhar|milh[aã]o) mais pr[óo]ximo\b", re.I),
)
# "As demonstrações são apresentadas em reais (R$)" is about the currency and declares no unit.
_DECLARED_REAIS = re.compile(r"\((?:valores )?(?:expressos |apresentados )?em reais ?[,)\u2013-]|\bvalores expressos em reais\b", re.I)


def declared_units(text: str) -> set[str]:
    """The units that a page declares for its amounts in reais. "R$ 3.700 milhões" declares nothing."""
    flat = " ".join(_WORD_BREAK.sub("", text).split())
    found = {_unit_of_word(match[1]) for pattern in _DECLARED for match in pattern.finditer(flat)}
    return found | ({"reais"} if _DECLARED_REAIS.search(flat) else set())


def unit_named(words: str) -> Optional[str]:
    """The unit that the copied words name. None when they name none, several, or another currency."""
    if re.search(r"(?<![Rr])\$|\b(?:USD|EUR)\b|d[óo]lar|euro", words, re.I):
        return None
    found = {_unit_of_word(match[0]) for match in re.finditer(rf"\b(?:{_UNIT_WORD}|milhar\b)", words, re.I)}
    if not found and re.search(r"\breais\b", words, re.I):
        return "reais"
    return found.pop() if len(found) == 1 else None


# The words that say on which side of a limit the level must be.
_THAN = r"(?:es)?\s+(?:(?:ou\s+)?igual\s+)?(?:(?:a|à|ao|de|que|do\s+que)\b|(?=[0-9]))"
_DIRECTION = re.compile(
    rf"\b(?P<less>menor|inferior|abaixo){_THAN}|\b(?P<more>maior|superior|acima){_THAN}"
    r"|(?P<most>[<≤]|\bm[áa]xim[oa]s?\b|\blimitad[oa]s?\s+a\b|\bexced\w+|\bultrapass\w+"
    r"|\bat[ée]\s+(?:o\s+limite\s+de\s+)?"
    r"(?=(?:R\$\s*)?(?:[0-9]{1,3}(?![0-9]|[/.][0-9]|\s+de\s+[a-zç]{3})|[0-9]+\.[0-9]{1,2}\s?[x%])))"
    r"|(?P<least>[>≥]|\bm[íi]nim[oa]s?\b|\bpelo\s+menos\b)", re.I)
# "não superior a", "não poderá ser superior a"; not "Não atingido" of the row above, "passivo não circulante"
_NOT = re.compile(r"\bn[ãa]o\s+(?:$|(?:pod|dev|sej|ser|est|fic)\w*\s[^.;:]{0,40}$)", re.I)
_WHEN = re.compile(r"\b(?:caso|quando|hip[óo]tese)\b[^.;:]*$", re.I)
_TO_NUMBER = re.compile(r"[\s=]*(?:[A-Z]{0,3}\$\s*)?(?=[0-9])")
# Any word or sign that can give a direction, also where _DIRECTION does not read one ("não deve superar 3,5x").
_SIDE = re.compile(r"[<>≤≥]|\b(?:m[áa]xim|m[íi]nim|maior|menor|superior|inferior|acima|abaixo|super[ae]|exced"
                   r"|ultrapass|limitad|pelo\s+menos|teto\b|piso\b)", re.I)
# The words that show a limit with no direction, in a sentence or, with a capital, as the heading of a column.
_LIMIT = re.compile(r"\b(?:limite|exigid|requerid)\w*", re.I)
_LIMIT_HEADING = re.compile(r"\b(?:Limite|LIMITE|Exigid|EXIGID|Requerid|REQUERID)\w*")
HEADING_CHARS = 400  # how far above a quote without such words they are looked for

_FOREIGN = ("USD", "EUR", "OTHER_FX")
_INDEXERS = {name: re.compile(words) for name, words in {
    "CDI": r"\b(?:CDI|DI)\b",
    "SELIC": r"\b(?i:selic)\b",
    "IPCA": r"\bIPCA",
    "TJLP_TLP": r"TJLP|\bTLP\b",
    "FIXED": r"(?i:\bpr[ée][\s=-]*fixad|\b(?:juros|taxas?) fix[oa]s?\b)",
    "USD": r"\bUSD\b|US\$|\bSOFR\b|(?i:\bd[óo]lar(?:es)?\b)",
    "EUR": r"\bEUR\b|€|(?i:\beuribor\b|\beuros?\b)",
    "OTHER_FX": r"\b(?:JPY|GBP|CNY|CHF|SONIA)\b|[£¥]|(?i:\b(?:ienes?|libras?|renminbi)\b)",
    "OTHER": r"\bTR\b|\bIGP-?M\b|\bINPC\b",
}.items()}

# The 1 indexer that a line names is not always its indexer: "PRE/IPCA", the name of an instrument, a basket.
_WITH_FIXED = re.compile(
    r"\bPR[EÉ]\s*/\s*(?:CDI|DI|SELIC|IPCA|TJLP|TLP)\b|\b(?:CDI|DI|SELIC|IPCA|TJLP|TLP)\s*/\s*PR[EÉ]\b")
_CDI_CERTIFICATE = re.compile(r"(?i:\bcertificados?\s+de\s+dep[óo]sitos?\s+interbanc[áa]rios?)[\s(\u2013-]*CDI\b")
_BASKET = re.compile(r"\bcesta\s+de\s+moedas\b", re.I)
_SWAP = re.compile(r"(?i:\bswaps?\b)|\bPR[EÉ]\b")  # a line that shows that its CDI is the one after the swap

Span = tuple[int, int]


def _inside(inner: Span, outer: Span) -> bool:
    return outer[0] <= inner[0] and inner[1] <= outer[1]


def _overlap(one: Span, other: Span) -> bool:
    return one[0] < other[1] and other[0] < one[1]


class PageText:
    """The text layer of 1 page, its normalized form with a way back, its numbers and its units."""

    def __init__(self, text: str) -> None:
        self.text = text
        plain, self._starts, self._ends = [], [], []
        start = 0
        while start < len(text):
            end = start + 1
            while end < len(text) and unicodedata.combining(text[end]):
                end += 1  # a letter and its accent can be 2 characters
            for char in unicodedata.normalize("NFKC", text[start:end]).casefold():
                if not IGNORED.fullmatch(char):
                    plain.append(char)
                    self._starts.append(start)
                    self._ends.append(end)
            start = end
        self.plain = "".join(plain)
        self.numbers = read_numbers(text)

    @cached_property
    def units(self) -> set[str]:
        return declared_units(self.text)

    @cached_property
    def _breaks(self) -> list[int]:
        return [match.start() for match in re.finditer("\n", self.text)]

    def matches(self, plain: str) -> list[Span]:
        """Every place of a normalized text, as a span of the original text."""
        found, at = [], self.plain.find(plain) if plain else -1
        while at >= 0:
            found.append((self._starts[at], self._ends[at + len(plain) - 1]))
            at = self.plain.find(plain, at + 1)
        return found

    def cuts(self, span: Span) -> bool:
        """True when the span starts or ends inside a number, also inside one that a space breaks."""
        for at in span:
            if any(number.start < at < number.end for number in self.numbers):
                return True
        before, after = self.text[max(0, span[0] - 6):span[0]], self.text[span[1]:span[1] + 6]
        first, last = self.text[span[0]:span[0] + 1], self.text[span[1] - 1:span[1]]
        return bool(
            (first.isdigit() and (_BROKEN_BEFORE.search(before) or before[-1:] in ("\ufffe", "\u00ad")))
            or (last.isdigit() and (_BROKEN_AFTER.match(after) or after[:1] in ("\ufffe", "\u00ad")))
        )

    def places(self, plain: str) -> list[Span]:
        return [span for span in self.matches(plain) if not self.cuts(span)]

    def numbers_in(self, span: Span) -> list[Number]:
        return [number for number in self.numbers if _inside((number.start, number.end), span)]

    def years_in(self, span: Span) -> list[Span]:
        """The bare years of a span. The year of a date such as "31 de dezembro de 2025" is not one."""
        return [
            match.span() for match in _YEAR.finditer(self.text, span[0], span[1])
            if not _DATE_BEFORE.search(self.text[max(0, match.start() - 20):match.start()])
        ]

    def distances_in(self, span: Span) -> list[Span]:
        """The periods in years or months of a span, such as "2 a 3 anos"."""
        return [match.span() for match in _DISTANCE.finditer(self.text, span[0], span[1])]

    def balance_years_above(self, at: int, reference: date) -> list[int]:
        """The years of the nearest balance dates ("31/12/2024") above a position, in lines with no amount.

        Only the day and month of the reference date count, so an issue date is none. A heading can break over lines:
        up to 3 lines above the nearest date count too, as far as the table above.
        """
        day = re.compile(rf"(?<![0-9]){reference.day}(?:([/.]){reference.month:02d}\1|\s+de\s+{_MONTHS.split('|')[reference.month - 1]}\s+de\s+)"
                         r"(20[0-9]{2}|[0-9]{2})(?![0-9])", re.I)
        lines = self.text[:self.text.rfind("\n", 0, at) + 1].split("\n")
        for number in range(len(lines) - 1, -1, -1):
            if day.search(lines[number]) and not _GROUPED.search(lines[number]):
                first = number
                while first > max(0, number - 3) and not _GROUPED.search(lines[first - 1]):
                    first -= 1
                return [int(found[2]) % 100 + 2000 for found in day.finditer("\n".join(lines[first:number + 1]))]
        return []

    def directions(self, start: int, end: int) -> list[tuple[Span, str]]:
        """The direction words of a stretch: (place, "<" or ">"), or "?" when they tell when the limit is broken."""
        found: list[tuple[Span, str]] = []
        for match in _DIRECTION.finditer(self.text, max(0, start - 100), end + 20):  # a word before can hold the negation
            if match.start() >= end:
                break
            sign = "<" if match.lastgroup in ("less", "most") else ">"
            before = self.text[max(found[-1][0][1] if found else 0, match.start() - 80):match.start()]
            if match.lastgroup in ("less", "more"):
                sign = "?" if _WHEN.search(before) else sign if not _NOT.search(before) else "<>"[sign == "<"]
            found.append((match.span(), sign))
        return [(place, sign) for place, sign in found if place[0] >= start]

    def number_after(self, at: int) -> Optional[int]:
        """Where the number starts that stands right after a position. A year is none."""
        gap = _TO_NUMBER.match(self.text, at)
        return next((number.start for number in self.numbers if gap and number.start == gap.end()
                     and (not number.fault or number.point is not None)), None)

    @cached_property
    def broken_headings(self) -> list[tuple[Span, list[str], int]]:
        """The column headings that break over 2 lines: (place, labels from left to right, number of columns).

        "Até | Entre um e | Acima de" over "um ano | dois anos | dois anos | Total" gives "Até um ano", "Entre um e
        dois anos", "Acima de dois anos" and 4 columns. Only equally many parts prove which ones go together, and the
        first line must hold nothing else. What the second one prints after its last period is 1 more column.
        """
        found, openings, start = [], [], 0
        for line in re.finditer("[^\n]+", self.text):
            ends, after = _parts(_DISTANCE, line[0])
            if ends and len(ends) == len(openings) and not re.search("[0-9]", after):
                labels = [f"{opening} {end}" for opening, end in zip(openings, ends)]
                found.append(((start, line.end()), labels, len(ends) + bool(after)))
            first, after = _parts(_OPENING, line[0])
            if first and not after:
                openings, start = first, line.start()
            elif ends or _GROUPED.search(line[0]):
                openings = []
        return found

    def broken_label(self, label: str) -> Optional[str]:
        """The printed form of a normalized label that only a broken heading prints."""
        return next((one for _, labels, _ in self.broken_headings for one in labels if normalize(one) == label), None)

    def cells(self, span: Span) -> list[Span]:
        """The numbers and dashes at the end of the table line of a span."""
        start, end = self.text.rfind("\n", 0, span[0]) + 1, self.text.find("\n", span[1])
        cells: list[Span] = []
        for word in reversed(list(re.finditer(r"\S+", self.text[:end if end >= 0 else None][start:]))):
            if not _CELL.fullmatch(word[0]):
                break
            cells.insert(0, (start + word.start(), start + word.end()))
        return cells

    def heading_above(self, at: int, after_year: int) -> Optional[Span]:
        """The nearest block of lines above a position that prints periods and no amount: the column headings."""
        lines = [0, *(position + 1 for position in self._breaks), len(self.text) + 1]
        line = bisect_right(lines, at) - 1
        end = None
        for number in range(line - 1, -2, -1):
            is_heading = number >= 0 and not _GROUPED.search(self.text, lines[number], lines[number + 1] - 1)
            if is_heading:
                end = lines[number + 1] - 1 if end is None else end
                continue
            if end is not None:
                block = (lines[number + 1], end)
                years = [span for span in self.years_in(block) if int(self.text[slice(*span)]) > after_year]
                if years or self.distances_in(block):
                    return block
            end = None
        return None


def _parts(pattern: re.Pattern, line: str) -> tuple[list[str], str]:
    """The matches of a pattern that stand one after the other at the start of a line, and the rest of the line."""
    parts, line = [], line.strip()
    while match := pattern.match(line):
        parts.append(" ".join(match[0].split()))
        line = line[match.end():].strip()
    return parts, line


# --- 1 item ------------------------------------------------------------------------------------


@dataclass(eq=False)
class _Fact:
    """An item that is proven by itself. `places` are the spans that prove it, each with its usable numbers."""

    table: str
    attempt: int
    index: int
    item: Any
    page: PageText
    places: list[tuple[Span, list[list[Number]]]]
    values: list[Decimal]
    factor: Optional[int]
    unit_basis: Optional[str]  # "stated", "pending" (the filed debt must agree) or None (no unit is known or needed)
    fields: dict[str, Any]
    order: tuple[int, float] = (0, 0)  # where the period of a bucket starts and ends, in months
    warnings: list[tuple[str, str]] = field(default_factory=list)
    span: Span = (0, 0)
    chosen: list[Number] = field(default_factory=list)
    occurrence: int = 1

    @cached_property
    def quote_plain(self) -> str:
        return normalize(self.page.text[slice(*self.places[0][0])])

    def same_content(self, other: "_Fact") -> bool:
        return (self.table, self.item.page, self.values, self.factor, self.fields) == (
            other.table, other.item.page, other.values, other.factor, other.fields)

    def same_item(self, other: "_Fact") -> bool:
        return self.same_content(other) and self.quote_plain == other.quote_plain

    def total(self) -> Decimal:
        return sum(self.values, Decimal(0))


def _clean_markdown(quote: str) -> str:
    lines = [line for line in quote.splitlines() if not re.fullmatch(r"[\s|:\-]*-[\s|:\-]*", line)]
    return re.sub(r"[|*_]", " ", "\n".join(lines))


class _Checker:
    page_class = PageText  # src/obligations/check.py reads 1 heading more

    def __init__(self, pages: Iterable[Page], *, run_id: str, reference_date: date, reader: str,
                 filed_debt: Optional[Decimal]) -> None:
        pages = list(pages)
        if len({(page.cd_cvm, page.id_doc) for page in pages}) != 1:
            raise ValueError("the pages are not of exactly 1 filing")
        self.source = {"cd_cvm": pages[0].cd_cvm, "id_doc": pages[0].id_doc, "run_id": run_id}
        self.pages = {page.page: self.page_class(page.text_layer) for page in pages}
        self.reference, self.reader, self.filed = reference_date, reader, filed_debt
        self.closes_in_december = (reference_date.month, reference_date.day) == (12, 31)
        self.result = CheckResult()
        self.kept: dict[str, list[_Fact]] = {table: [] for table in TABLES}

    # The quote

    def _locate(self, item: Any, numbers: list[str]) -> tuple[PageText, list[Span]]:
        page = self.pages.get(item.page)
        if page is None:
            raise Rejected("page_not_read", f"page {item.page} was not given")
        forms = [normalize(item.quote)]
        if self.reader == "vision":
            forms.append(normalize(_clean_markdown(item.quote)))
        rest = forms[-1]
        for number in numbers:
            rest = rest.replace(normalize(number), "", 1)
        if sum(char.isalnum() for char in rest) < MIN_TEXT_CHARS:
            raise Rejected("quote_too_short", "the quote needs the text of the line beside the numbers")
        if len(forms[-1]) > MAX_QUOTE_CHARS:
            raise Rejected("quote_too_long", f"{len(forms[-1])} characters without spaces")
        found = next((spans for form in forms if (spans := page.matches(form))), [])
        if not found:
            other = [number for number, text in self.pages.items() if any(text.places(form) for form in forms)]
            raise Rejected("quote_not_on_page", f"it is on page {other[0]}" if other else "no such text on the page")
        whole = [span for span in found if not page.cuts(span)]
        if not whole:
            raise Rejected("quote_cuts_number", "the quote starts or ends inside a number of the page")
        return page, whole

    # The numbers

    @staticmethod
    def _parse(text: str, dash: str, bad: str, parse=parse_number) -> Decimal:
        if text.strip() and text.strip() in MINUS_SIGNS:
            raise Rejected(dash, "a dash is an empty cell")
        try:
            return parse(text)
        except ValueError as error:
            raise Rejected(bad, str(error)) from None

    @staticmethod
    def _find(numbers: list[Number], values: list[Decimal], missing: str, wrong: str, refuse) -> list[list[Number]]:
        """For each value the numbers of the quote that can be it. 2 equal values need 2 numbers."""
        usable = []
        for value in values:
            equal = [number for number in numbers if number.value == value]
            good = [number for number in equal if refuse(number) is None]
            if not equal and value and any(number.value == -value for number in numbers):
                raise Rejected("sign_mismatch", f"the page prints {-value} for {value}")
            if not equal:
                raise Rejected(missing, f"{value} is not a number of the quote")
            if not good:
                raise Rejected(wrong, f"{equal[0].raw} is {refuse(equal[0])}")
            if len(good) < values.count(value):
                raise Rejected(missing, f"the quote prints {value} only {len(good)} time")
            usable.append(good)
        return usable

    def _unit(self, item: Any, page: PageText, places: list[tuple[Span, list[list[Number]]]]) -> tuple[Optional[int], Optional[str]]:
        """(factor, basis) from the printed unit that is nearest to the numbers."""
        beside = {number.unit for _, usable in places for numbers in usable for number in numbers}
        if len(beside) > 1:
            raise Rejected("quote_ambiguous", "the numbers that match have different units")
        near = beside.pop() if beside else None
        declared = {near} if near else page.units or set().union(*(other.units for other in self.pages.values()))
        claimed = item.unit or "not_stated"
        if len(declared) > 1:
            return None, None
        words = item.unit_as_written or ""
        plain = normalize(words)
        copied = bool(plain) and unit_named(words) is not None and any(plain in other.plain for other in self.pages.values())
        if not declared:
            return None, "pending" if claimed == "not_stated" or not copied else None
        printed = next(iter(declared))
        if claimed not in ("not_stated", printed):
            raise Rejected("unit_conflict", f"the item says {claimed}, the text nearest to it says {printed}")
        if not near and printed != "reais" and any(
            re.search(r"\..*,[0-9]{2}$", number.raw) for _, usable in places for numbers in usable for number in numbers
        ):
            raise Rejected("unit_conflict", f"an amount printed with cents on a page in {printed}")
        if claimed == "not_stated" and not near and set().union(*(other.units for other in self.pages.values())) == {printed}:
            return UNIT_FACTORS[printed], "pending"
        if claimed != printed or not copied or unit_named(words) != printed:
            raise Rejected("unit_not_copied", f"the pages print the unit ({printed}), and unit_as_written does not prove it")
        return UNIT_FACTORS[printed], "stated"

    def _amounts(self, item: Any, outflow: bool = False, narrow=None):
        """(page, places, values, factor, basis) of an item with amounts. `narrow` filters the numbers of a span."""
        if len(item.amounts) > 2:
            raise Rejected("too_many_amounts", f"{len(item.amounts)} amounts")
        claims = [self._parse(text, "amount_is_a_dash", "amount_not_a_number") for text in item.amounts]
        page, spans = self._locate(item, item.amounts)
        if any("%" in text for text in item.amounts):
            raise Rejected("not_an_amount", "a percentage")
        if any(claim < 0 for claim in claims) and not (outflow and all(claim < 0 for claim in claims)):
            raise Rejected("negative_amount", "a deduction is not a debt")
        places, error = [], None
        for span in spans:
            try:
                if _PARENT_LINE.match(page.text[slice(*span)]):
                    raise Rejected("parent_company_line", "the line is of the parent company, not consolidated")
                if (years := page.balance_years_above(span[0], self.reference)) and max(years) < self.reference.year:
                    raise Rejected("prior_year_table", f"the heading above the line is of {max(years)}")
                numbers = page.numbers_in(span)
                if narrow is not None:
                    numbers = narrow(page, span, numbers)
                usable = self._find(numbers, claims, "amount_not_in_quote", "not_an_amount", Number.not_an_amount)
                if len(claims) == 2:
                    small, large = sorted(abs(claim) for claim in claims)
                    if small and any(number.value is not None and abs(number.value) == large - small
                                     and number.not_an_amount() is None for number in numbers):
                        raise Rejected("amounts_overlap", f"the line also prints {large - small}: {large} is a total")
            except Rejected as rejected:
                error = error or rejected
            else:
                places.append((span, usable))
        if not places:
            raise error
        factor, basis = self._unit(item, page, places) if claims else (None, None)
        return page, places, [abs(claim) for claim in claims], factor, basis

    def _names(self, item: Any, page: PageText, **names: Optional[str]) -> list[tuple[str, str]]:
        """Warn when a copied name is not on the pages. Refuse a name with a number that its page does not print."""
        warnings = []
        printed = set(re.findall("[0-9]+", page.text))
        for name, words in names.items():
            if not words:
                continue
            if missing := [digits for digits in re.findall("[0-9]+", words) if digits not in printed]:
                raise Rejected("name_number_not_on_page", f"{name}: {missing[0]}")
            if not any(normalize(words) in other.plain for other in self.pages.values()):
                warnings.append(("name_not_on_pages", f"page {item.page}, {name}: {words[:80]}"))
        return warnings

    def _accept(self, fact: _Fact) -> _Fact:
        """Try the contract now, so that an item that it refuses cannot stand in the way of another one."""
        self._record(fact, fact.factor or (10**6 if fact.unit_basis == "pending" else None))
        return fact

    def debt_line(self, item: Any, attempt: int, index: int) -> _Fact:
        page, places, values, factor, basis = self._amounts(item)
        spans = [span for span, _ in places]
        self._check_indexer(item, page.text[slice(*spans[0])])
        warnings = self._names(item, page, lender=item.lender, instrument=item.instrument)
        rate = item.stated_rate or None
        if rate and not any(_inside(place, spans[0]) for place in page.places(normalize(rate))):
            warnings.append(("rate_not_in_quote", f"page {item.page}, written as null: {rate[:80]}"))
            rate = None
        fields = {"indexer": item.indexer, "currency": item.currency or None, "swapped_to_cdi": item.swapped_to_cdi,
                  "lender": item.lender or None, "instrument": item.instrument or None, "stated_rate": rate}
        return self._accept(_Fact("debt_line", attempt, index, item, page, places, values, factor, basis, fields, warnings=warnings))

    @staticmethod
    def _check_indexer(item: Any, quote: str) -> None:
        """A quote that names exactly 1 indexer decides, except in the cases of the module docstring."""
        words = _WORD_BREAK.sub("", quote)
        named = [name for name, pattern in _INDEXERS.items() if pattern.search(words)]
        after_swap = named == ["CDI"] and (item.indexer in _FOREIGN or (item.swapped_to_cdi and _SWAP.search(words)))
        if item.indexer == "OTHER":
            without = _CDI_CERTIFICATE.sub("", words)
            unclear = _WITH_FIXED.search(words) or (
                without != words and not any(pattern.search(without) for pattern in _INDEXERS.values()))
        else:
            unclear = item.indexer == "OTHER_FX" and not item.currency and _BASKET.search(words)
        fixed_abroad = named == ["FIXED"] and item.indexer in _FOREIGN
        if len(named) == 1 and named[0] != item.indexer and not (unclear or after_swap or fixed_abroad):
            raise Rejected("indexer_mismatch", f"the quote names {named[0]}, not {item.indexer}")

    def maturity_bucket(self, item: Any, attempt: int, index: int, ends: set[int]) -> _Fact:
        if not item.amounts:
            raise Rejected("no_amount", "a bucket needs an amount")
        page = self.pages.get(item.page)
        label = normalize(item.period_label)
        if page is not None and (not label or not (self._label_places(page, label) or page.broken_label(label))):
            raise Rejected("label_not_on_page", item.period_label[:80])
        years = self._calendar(item) if item.period_basis == "calendar" else self._relative(item, label, ends)
        warnings: list[tuple[str, str]] = []

        def narrow(page: PageText, span: Span, numbers: list[Number]) -> list[Number]:
            return self._of_the_period(item, label, page, span, numbers, warnings)

        page, places, values, factor, basis = self._amounts(item, item.printed_as_outflow, narrow)
        relative, printed = item.period_basis == "relative", self._label_places(page, label)
        fields = {
            "period_label": page.text[slice(*printed[0])] if printed else page.broken_label(label),
            "period_basis": item.period_basis, "from_months": item.from_months if relative else None,
            "to_months": item.to_months if relative else None, "first_year": years[0], "last_year": years[1],
            "amount_basis": item.amount_basis, "includes_leases": item.includes_leases,
        }
        months = (item.from_months, item.to_months) if relative else (
            (years[0] - self.reference.year - 1) * 12, None if years[1] is None else (years[1] - self.reference.year) * 12)
        order = (months[0], float("inf") if months[1] is None else months[1])
        return self._accept(_Fact("maturity_bucket", attempt, index, item, page, places, values, factor, basis, fields,
                                  order, warnings))

    @staticmethod
    def _label_places(page: PageText, label: str) -> list[Span]:
        """Where a label is printed. "Circulante" inside "Não circulante" is another label."""
        spans = page.places(label)
        if label == "circulante":
            spans = [span for span in spans if not re.search(r"n[ãa]o[\s\ufffe\u00ad\-]*$", page.text[max(0, span[0] - 12):span[0]], re.I)]
        return spans

    def _of_the_period(self, item: Any, label: str, page: PageText, span: Span, numbers: list[Number],
                       warnings: list[tuple[str, str]]) -> list[Number]:
        """The numbers of a span that can belong to the period of the item.

        A line that prints periods must print this one, and no other period can stand between it and the amount. For
        a line that prints none, the periods are column headings: the nearest headings above must print this one.
        """
        labels = [place for place in self._label_places(page, label) if _inside(place, span)]
        marks = page.years_in(span) + page.distances_in(span)
        if not labels:
            if marks or (label == "circulante" and label in normalize(page.text[slice(*span)])):
                raise Rejected("label_mismatch", f"the quote is the line of another period, not of {item.period_label[:60]}")
            if label != "circulante":
                block = page.heading_above(span[0], self.reference.year)
                if block is None:
                    warnings.append(("label_place_unclear", f"page {item.page}: {item.period_label[:60]}"))
                else:
                    if not any(_inside(place, block) for place in self._label_places(page, label)):
                        numbers = self._of_the_column(item, label, page, span, block, numbers)
                    closed = [int(year) for year in _ANY_YEAR.findall(page.text[slice(*block)]) if int(year) <= self.reference.year]
                    if closed and max(closed) < self.reference.year:
                        raise Rejected("prior_year_table", f"the headings above the line are of {max(closed)}")
            return numbers
        others = [mark for mark in marks if not any(_overlap(mark, place) for place in labels)]
        amounts = [number.start for number in numbers if number.not_an_amount() is None]
        label_first = min(place[0] for place in labels + others) < min(amounts, default=span[1])
        kept = []
        for number in numbers:
            for place in labels:
                between = (place[1], number.start) if number.start >= place[1] else (number.end, place[0])
                if others and label_first != (number.start >= place[1]):
                    continue
                if not any(between[0] <= mark[0] < between[1] for mark in others):
                    kept.append(number)
                    break
        if not kept:
            raise Rejected("label_mismatch", f"no number of the quote belongs to {item.period_label[:60]}")
        return kept

    @staticmethod
    def _of_the_column(item: Any, label: str, page: PageText, span: Span, block: Span,
                       numbers: list[Number]) -> list[Number]:
        """The number below a heading that breaks over 2 lines. The line must have 1 cell for each column."""
        name = item.period_label[:60]
        broken = [heading for heading in page.broken_headings if _inside(heading[0], block)][-1:]
        column = next((at for _, labels, _ in broken for at, one in enumerate(labels) if normalize(one) == label), None)
        if column is None:
            raise Rejected("label_mismatch", f"the nearest headings above the line do not print {name}")
        if any(_PARENT_LINE.match(line) for line in page.text[slice(*block)].splitlines()):
            raise Rejected("parent_company_line", "the heading is of the parent company, not consolidated")
        cells = page.cells(span)
        if len(cells) != broken[0][2]:
            raise Rejected("label_mismatch", f"{len(cells)} cells for {broken[0][2]} columns, so {name} is not clear")
        return [number for number in numbers if _inside((number.start, number.end), cells[column])]

    def _calendar(self, item: Any) -> tuple[int, Optional[int]]:
        label = " ".join(unicodedata.normalize("NFKC", item.period_label).casefold().split())
        printed = [int(year) for year in re.findall(r"(?<![0-9])[0-9]{4}(?![0-9])", label)]
        given = [item.first_year, item.last_year]
        if item.first_year is None:
            raise Rejected("no_first_year", item.period_label[:80])
        if any(year is not None and not re.fullmatch("[0-9]{4}", year) for year in given) or not printed:
            raise Rejected("label_years_mismatch", f"{given} for the label {label[:60]}")
        first, last = (None if year is None else int(year) for year in given)
        excluded = bool(re.search(r"\b(?:ap[óo]s|depois de|posterior(?:es)? a|acima de|mais de|superior a)\s+(?:de )?[0-9]{4}", label))
        is_open = excluded or bool(re.search(r"em diante|ap[óo]s|a partir|seguintes|posterior|demais|adiante", label))
        if len(printed) > 2 or first != printed[0] or (last is None) != is_open or (last is not None and last != printed[-1]) \
                or (len(printed) == 2 and is_open) or item.starts_after_first_year != excluded:
            raise Rejected("label_years_mismatch", f"{given} for the label {label[:60]}")
        start = first + excluded
        # A year that ends with the reference date, or before it, is a maturity of the prior-year column.
        if (last or start) < self.reference.year + self.closes_in_december:
            raise Rejected("period_before_reference", f"{label[:60]} is not after {self.reference}")
        return start, last

    def _relative(self, item: Any, label: str, ends: set[int]) -> tuple[int, Optional[int]]:
        start, end = item.from_months, item.to_months
        if start is None or start < 0 or (end is not None and end <= start) or (end or start) > 1200:
            raise Rejected("label_months_mismatch", f"months {start} to {end}")
        if label == "circulante":
            if (start, end) != (0, 12):
                raise Rejected("label_months_mismatch", "Circulante is months 0 to 12")
        elif not self._months_agree(item.period_label, start, end, ends):
            raise Rejected("label_months_mismatch", f"months {start} to {end} for the label {item.period_label[:60]}")
        return calendar_years(self.reference, start, end)

    @staticmethod
    def _months_agree(label: str, start: int, end: Optional[int], ends: set[int]) -> bool:
        """The last number of the label is the end. The start is the first number, or 1 less ("de 2 a 3 anos" after
        "até 1 ano"). A label with 1 number can also start where another bucket of the page ends."""
        label = " ".join(unicodedata.normalize("NFKC", label).casefold().split())
        size, numbers = None, []
        for count, unit in reversed(re.findall(rf"\b({_COUNT})\b\s*(anos?|m[eê]s(?:es)?|dias?)?", label)):
            size = {"a": 12, "m": 1, "d": 0}[unit[0]] if unit else size
            if not size:
                return False  # days, or no unit at all
            months = size * (_NUMBER_WORDS.get(count) or int(count))
            numbers.insert(0, (months, {months, months - size} - {0}))
        if not 1 <= len(numbers) <= 2:
            return False
        first, last = numbers[0], numbers[-1]
        if re.search(r"em diante|acima|mais (?:de|que)|ap[óo]s|a partir|superior|maior|depois", label):
            from_heading = {first[0]} if not re.search(r"em diante|a partir", label) else first[1]
            return len(numbers) == 1 and end is None and start in from_heading | ends
        if end != last[0]:
            return False
        return start in (first[1] if len(numbers) == 2 else ends | {0})

    def covenant(self, item: Any, attempt: int, index: int) -> _Fact:
        texts = [item.threshold] + ([] if item.current_level is None else [item.current_level])
        values = [self._parse(text, bad, bad, parse_level)
                  for text, bad in zip(texts, ("threshold_not_a_number", "level_not_a_number"))]
        page, spans = self._locate(item, texts)

        def refuse(number: Number) -> Optional[str]:
            if number.fault or number.rate:
                return number.fault or "a rate"
            is_amount = number.in_reais or number.foreign or number.unit is not None
            if item.level_unit == "reais":
                return "not an amount in reais" if number.percent or number.ratio or number.foreign else None
            if item.level_unit == "percent":
                return None if number.percent and not is_amount else "not a percentage"
            return "not a ratio" if number.percent or is_amount else None

        places, error = [], None
        for span in spans:
            try:
                numbers = page.numbers_in(span)
                pointed = [replace(one, value=one.point, fault=None) for one in numbers if one.point is not None]
                missing = ("threshold_not_in_quote", "level_not_in_quote")
                usable = [self._find(pointed if has_point(text) else numbers, [value], code,
                                     "level_unit_mismatch", refuse)[0]
                          for text, value, code in zip(texts, values, missing)]
                limits = {page.number_after(place[1]) for place, _ in page.directions(*span)}
                if len(usable) == 2 and all(number.start in limits for number in usable[1]) and not any(
                        number.start in limits for number in usable[0]):
                    raise Rejected("limit_and_level_swapped", f"the direction stands beside {item.current_level}")
                faults = [self._comparator_fault(page, span, number, item.comparator) for number in usable[0]]
                usable[0] = [number for number, fault in zip(usable[0], faults) if fault is None]
                if not usable[0]:
                    raise faults[0]
                if len(usable) == 2 and len({number.start for numbers in usable for number in numbers}) < 2:
                    raise Rejected("level_not_in_quote", "the limit and the level are the same printed number")
            except Rejected as rejected:
                error = error or rejected
            else:
                places.append((span, usable))
        if not places:
            raise error
        factor = basis = None
        if item.level_unit == "reais":
            factor, basis = self._unit(item, page, places)
            if basis != "stated":
                raise Rejected("unit_unknown", "a limit in reais needs a printed unit that the item copies")
        warnings = self._names(item, page, metric_as_written=item.metric_as_written, instrument=item.instrument)
        names = ("metric", "metric_as_written", "comparator", "level_unit", "test_frequency", "compliance_status")
        fields = {**{name: getattr(item, name) for name in names}, "instrument": item.instrument or None}
        return self._accept(_Fact("covenant", attempt, index, item, page, places, values, factor, basis, fields, warnings=warnings))

    @staticmethod
    def _comparator_fault(page: PageText, span: Span, number: Number, comparator: str) -> Optional[Rejected]:
        """The nearest words before the limit decide, in the quote or, when it has none, just above it.

        A printed sign must be the same one. Words only decide the direction: "menor que" may come as <=. "not_stated"
        is right only when nothing gives a direction and a word shows that the number is the limit.
        """
        before = re.search(r"([<>=≤≥]+)\s*(?:R\$\s*)?$", page.text[max(0, number.start - 12):number.start])
        sign = {"≤": "<=", "=<": "<=", "≥": ">=", "=>": ">="}.get(before[1], before[1]) if before else "="
        if sign not in ("=", comparator):
            return Rejected("comparator_mismatch", f"the page prints {sign}, not {comparator}")
        found = page.directions(span[0], number.start)
        if not found:  # "3,5x (máximo)", or a heading. A word with its own number is of another limit
            above = page.directions(max(0, span[0] - HEADING_CHARS), span[0])
            after = page.directions(number.end, min(span[1], number.end + 20))[:1]
            found = [(place, side) for place, side in above + after if page.number_after(place[1]) is None]
        if comparator == "not_stated":
            return _Checker._not_stated_fault(page, span, number, found[-1][0] if found else None)
        if not found:
            return Rejected("comparator_not_stated", "no word or sign of the quote gives the direction")
        if found[-1][1] not in ("?", comparator[0]):
            return Rejected("comparator_mismatch", f"the page prints {' '.join(page.text[slice(*found[-1][0])].split())}")
        return None

    @staticmethod
    def _not_stated_fault(page: PageText, span: Span, number: Number, side: Optional[Span]) -> Optional[Rejected]:
        """Why "not_stated" is wrong: the page gives a direction, or nothing shows that the number is a limit."""
        line_end = page.text.find("\n", number.end, number.end + 20)
        sides = [place for place, _ in page.directions(max(0, number.start - 60), number.start)
                 if page.number_after(place[1]) == number.start]  # the quote can leave the words out
        sides += [place for place, _ in page.directions(number.end, line_end if line_end >= 0 else number.end + 20)]
        sides += [match.span() for match in _SIDE.finditer(page.text, *span)]
        if side or sides:
            words = " ".join(page.text[slice(*(side or sides[0]))].split())
            return Rejected("comparator_mismatch", f"the page prints {words}")
        usable = [one for one in page.numbers if not one.fault or one.point is not None]
        words = [match.end() for match in _LIMIT.finditer(page.text, *span)]
        if words:  # the first number after the word is the limit
            shown = number.start in {next((one.start for one in usable if one.start >= at), None) for at in words}
        else:  # a heading above. One with a number in the rest of its line is of another limit
            above = _LIMIT_HEADING.finditer(page.text, max(0, span[0] - HEADING_CHARS), span[0])
            rests = [re.compile("[^\n]*").match(page.text, match.end(), span[0]).span() for match in above]
            shown = any(not any(start <= one.start < end for one in usable) for start, end in rests)
        if shown:
            return None
        return Rejected("limit_not_stated", f"no word such as \"limite\" shows that {number.raw} is the limit")

    # Items together

    def _drop(self, fact_or_item: Any, table: str, attempt: int, index: int, reason: str, detail: str) -> None:
        item = fact_or_item.item if isinstance(fact_or_item, _Fact) else fact_or_item
        self.result.drops.append(Drop(table, attempt, index, reason, detail, item.model_dump()))

    def _refuse(self, fact: _Fact, reason: str, detail: str) -> None:
        self._drop(fact, fact.table, fact.attempt, fact.index, reason, detail)

    def _again(self, fact: _Fact, owner: _Fact) -> None:
        """The same fact a second time: a repeat in the retry is expected, in 1 reply it is a duplicate."""
        if owner.attempt < fact.attempt:
            self.result.repeated += 1
        else:
            self._refuse(fact, "duplicate", f"item {owner.index} of the same reply")

    def _claimed(self, table: str, page: PageText) -> dict[int, _Fact]:
        return {number.start: fact for fact in self.kept[table] if fact.page is page for number in fact.chosen}

    def _keep(self, fact: _Fact, span: Span, chosen: list[Number]) -> None:
        fact.span, fact.chosen = span, chosen
        self.kept[fact.table].append(fact)

    def _remove(self, facts: Iterable[_Fact], attempt: int, reason: str, detail: str) -> None:
        """Drop kept items of this reply that are in conflict with another one. Older ones are never touched."""
        for fact in {id(fact): fact for fact in facts}.values():
            if fact.attempt == attempt and fact in self.kept[fact.table]:
                self.kept[fact.table].remove(fact)
                self._refuse(fact, reason, detail)

    def _next_place(self, fact: _Fact) -> Optional[int]:
        """Index of the first place that no equal item took. None, and the item is counted, when there is none."""
        equal = [other for other in self.kept[fact.table] if other.same_item(fact)]
        if equal and equal[0].attempt < fact.attempt:
            self._again(fact, equal[0])
            return None
        for place, (span, _) in enumerate(fact.places):
            if not any(_overlap(span, other.span) for other in equal):
                fact.occurrence = len(equal) + 1
                return place
        self._again(fact, equal[0])
        return None

    def _place_debt_lines(self, facts: list[_Fact]) -> None:
        conflicts: list[tuple[_Fact, list[_Fact]]] = []
        for fact in facts:
            place = self._next_place(fact)
            if place is None:
                continue
            table, claimed = self.kept["debt_line"], self._claimed("debt_line", fact.page)
            reason: list[_Fact] = []
            for number in range(place, len(fact.places)):
                span, usable = fact.places[number]
                line = [other for other in table if other.page is fact.page and _overlap(other.span, span)]
                chosen: list[Number] = []
                for numbers in usable:
                    chosen += [next((n for n in numbers if n.start not in claimed and n not in chosen), None)]
                rivals = [claimed[n.start] for numbers in usable for n in numbers if n.start in claimed] if None in chosen else []
                # The same amount twice in 1 line is 1 debt that the page prints in 2 columns.
                rivals += [other for other in line if other.values and fact.values and other.total() == fact.total()]
                rivals += [other for other in line if not (other.values and fact.values) and other.fields["indexer"] == fact.fields["indexer"]]
                if not rivals:
                    self._keep(fact, span, chosen)
                    break
                reason = reason or rivals
            else:
                same = next((other for other in reason if other.same_content(fact) or not (fact.values and other.values)), None)
                if same:
                    self._again(fact, same)
                else:
                    conflicts.append((fact, reason))
        detail = "another item uses the same printed number"
        for fact, rivals in conflicts:
            self._refuse(fact, "number_already_used", detail)
            self._remove(rivals, fact.attempt, "number_already_used", detail)

    def _place_buckets(self, facts: list[_Fact]) -> None:
        lines: dict[tuple[int, str, int], list[_Fact]] = defaultdict(list)
        for fact in facts:
            before = [other for other in self.kept["maturity_bucket"] if other.same_item(fact)]
            if before:
                self._again(fact, before[0])
                continue
            equal = sum(other.same_item(fact) for key, line in lines.items() if key[:2] == (fact.item.page, fact.quote_plain) for other in line)
            if equal and equal >= len(fact.places):
                self._refuse(fact, "duplicate", "the page prints the line only once")
                continue
            fact.occurrence = equal + 1
            lines[fact.item.page, fact.quote_plain, equal].append(fact)
        for (_, _, copy), line in lines.items():
            self._place_line(line, copy)

    def _place_line(self, line: list[_Fact], copy: int) -> None:
        """Give each bucket of 1 table line its own number, with periods and numbers in the same order."""
        attempt, error, rivals = line[0].attempt, None, []
        numbers_at = [dict(fact.places) for fact in line]
        spans = [span for span, _ in line[0].places if all(span in places for places in numbers_at)]
        if not spans:
            error = Rejected("quote_ambiguous", "the page prints the line in 2 tables, and the items do not fit the same one")
        for span in spans[copy:]:
            fixed = [other for other in self.kept["maturity_bucket"] if other.page is line[0].page and _overlap(other.span, span)]
            new = []
            for fact in line:
                owner = next((other for other in fixed if other.same_content(fact)), None)
                if owner is None:
                    new.append(fact)
            if not new:
                for fact in line:
                    self._again(fact, next(other for other in fixed if other.same_content(fact)))
                return
            last_end, last_order, chosen_by = -1, None, {}
            try:
                for fact in sorted(fixed + new, key=lambda fact: (fact.order, fact.attempt, fact.index)):
                    if last_order == fact.order:
                        raise Rejected("period_given_twice", "2 items give the same period of 1 table line")
                    chosen: list[Number] = fact.chosen if fact in fixed else []
                    if not chosen:
                        at = last_end
                        for numbers in dict(fact.places)[span]:
                            number = next((n for n in numbers if n.start > at and n not in chosen), None)
                            if number is None:
                                raise Rejected("column_order", "the periods and the amounts of the line are in different orders")
                            chosen.append(number)
                    if min(number.start for number in chosen) <= last_end:
                        raise Rejected("column_order", "the periods and the amounts of the line are in different orders")
                    chosen_by[id(fact)] = chosen
                    last_end, last_order = max(number.start for number in chosen), fact.order
            except Rejected as rejected:
                if error is None:
                    error, rivals = rejected, fixed
                continue
            for fact in line:
                if fact in new:
                    self._keep(fact, span, chosen_by[id(fact)])
                else:
                    self._again(fact, next(other for other in fixed if other.same_content(fact)))
            return
        error = error or Rejected("duplicate", "the page prints the line only once")
        for fact in line:
            self._refuse(fact, error.reason, error.detail)
        self._remove(rivals, attempt, error.reason, error.detail)

    def _place_covenants(self, facts: list[_Fact]) -> None:
        contradictions: list[_Fact] = []
        for fact in facts:
            place = self._next_place(fact)
            if place is None:
                continue
            span, usable = fact.places[place]
            rivals = [other for other in self.kept["covenant"] if other.page is fact.page and _overlap(other.span, span)]
            taken = {other.chosen[1].start for other in rivals if len(other.chosen) == 2}
            chosen = [usable[0][0]]
            if len(usable) == 2:
                free = [number for number in usable[1] if number not in chosen]
                if not free:  # the limit can be the other of 2 equal numbers
                    chosen, free = [usable[0][-1]], [number for number in usable[1] if number is not usable[0][-1]]
                chosen.append(next((number for number in free if number.start not in taken), free[0]))
            same = [other for other in rivals if [n.start for n in other.chosen] == [n.start for n in chosen]]
            older = [other for other in rivals if other.attempt < fact.attempt and other.chosen[0] == chosen[0]
                     and (other in same or len(chosen) == 1 or len(other.chosen) == 1)]
            if older:
                self._again(fact, older[0])
                continue
            what = ("metric", "comparator", "level_unit")
            against = [other for other in same if any(other.fields[name] != fact.fields[name] for name in what)]
            contradictions += [*against, fact] if against else []
            self._keep(fact, span, chosen)
        self._remove(contradictions, facts[0].attempt if facts else 0, "number_already_used", "2 items read the same limit in 2 ways")

    def _repeats_circulante(self, attempt: int) -> None:
        """Drop the row "Circulante" that repeats, with the same amount, the first year of its own schedule."""
        for fact in [fact for fact in self.kept["maturity_bucket"] if self._is_circulante(fact)]:
            for other in self._schedule_of(fact):
                if other.order == fact.order and other.total() == fact.total():
                    late = fact if fact.attempt == attempt else other
                    self._remove([late], attempt, "period_given_twice", "Circulante repeats a period of the same schedule")

    @staticmethod
    def _is_circulante(fact: _Fact) -> bool:
        return normalize(fact.fields["period_label"]) == "circulante"

    def _schedule_of(self, fact: _Fact) -> list[_Fact]:
        """The other buckets of the same page and the same amount_basis."""
        return [other for other in self.kept["maturity_bucket"] if other is not fact and other.page is fact.page
                and other.fields["amount_basis"] == fact.fields["amount_basis"] and not self._is_circulante(other)]

    def read(self, reply: Extraction, attempt: int, ends: dict[tuple[int, str], set[int]]) -> None:
        for bucket in reply.maturity_buckets:
            if bucket.period_basis == "relative" and bucket.to_months:
                ends[bucket.page, bucket.amount_basis].add(bucket.to_months)
        for table, name in LISTS.items():
            facts = []
            for index, item in enumerate(getattr(reply, name)):
                more = (ends[item.page, item.amount_basis],) if table == "maturity_bucket" else ()
                try:
                    fact = getattr(self, table)(item, attempt, index, *more)
                    if fact.factor:
                        self._check_size(fact, fact.factor)
                    facts.append(fact)
                except Rejected as rejected:
                    self._drop(item, table, attempt, index, rejected.reason, rejected.detail)
            {"debt_line": self._place_debt_lines, "maturity_bucket": self._place_buckets, "covenant": self._place_covenants}[table](facts)
        self._repeats_circulante(attempt)
        if self.result.inferred_factor is None:
            self.result.inferred_factor = self._infer()

    # The unit that no page prints

    def _infer(self) -> Optional[int]:
        if not self.filed:
            return None
        groups: dict[Any, list[Decimal]] = defaultdict(list)
        for table in ("debt_line", "maturity_bucket"):
            for fact in self.kept[table]:
                if fact.unit_basis == "pending":
                    groups[(table, fact.item.page, fact.fields["amount_basis"]) if table == "maturity_bucket" else table].append(fact.total())
        low, high = (bound * self.filed for bound in INFER_BOUNDS)
        found = {
            factor for amounts in groups.values() if len(amounts) >= INFER_MIN_AMOUNTS
            for factor in UNIT_FACTORS.values() if low <= sum(amounts) * factor <= high
        }
        return found.pop() if len(found) == 1 else None

    # The records

    def _check_size(self, fact: _Fact, factor: int) -> None:
        if fact.table != "covenant" and self.filed and fact.total() * factor > MAX_SHARE_OF_FILED_DEBT * self.filed:
            raise Rejected("amount_above_filed_debt", f"{fact.total() * factor} against a filed debt of {self.filed}")

    def _record(self, fact: _Fact, factor: Optional[int], basis: Optional[str] = "stated") -> FactRecord:
        span = fact.span if fact.span != (0, 0) else fact.places[0][0]
        common = {**self.source, "page": fact.item.page, "quote": fact.page.text[slice(*span)],
                  "occurrence": fact.occurrence, **fact.fields}
        if fact.table == "covenant":
            threshold, level = fact.values[0], fact.values[1] if len(fact.values) == 2 else None
            in_reais = fact.fields["level_unit"] == "reais"
            size = Decimal(factor or 1)
            amounts = {
                "threshold": EXACT.multiply(threshold, size), "current_level": None if level is None else EXACT.multiply(level, size),
                "threshold_as_written": threshold if in_reais else None, "current_level_as_written": level if in_reais else None,
                "unit_factor": factor if in_reais else None, "unit_basis": basis if in_reais else None,
            }
        elif not fact.values or factor is None:
            amounts = dict.fromkeys(("amount_brl", "amount_as_written", "unit_factor", "unit_basis"))
        else:
            amounts = {"amount_brl": EXACT.multiply(fact.total(), Decimal(factor)), "amount_as_written": fact.total(),
                       "unit_factor": factor, "unit_basis": basis}
        if fact.table == "maturity_bucket" and factor is None:
            raise Rejected("unit_unknown", "no page prints the unit, and the filed debt does not show it")
        try:
            return TABLES[fact.table](**common, **amounts)
        except ValidationError as error:
            first = error.errors()[0]
            raise Rejected("contract", ": ".join([*map(str, first["loc"]), first["type"]])) from None

    def _circulante_as_year(self, fact: _Fact) -> None:
        others = self._schedule_of(fact)
        if self.closes_in_december and others and all(other.fields["period_basis"] == "calendar" for other in others):
            year = self.reference.year + 1
            fact.fields.update(period_basis="calendar", from_months=None, to_months=None, first_year=year, last_year=year)

    def _warn(self, code: str, detail: str) -> None:
        self.result.warnings.append((code, detail))

    def _check_gaps(self) -> None:
        """Warn when a bucket does not start where the one before it ends, or when a period comes twice."""
        schedules: dict[Any, list[_Fact]] = defaultdict(list)
        for fact in self.kept["maturity_bucket"]:
            schedules[fact.item.page, fact.fields["amount_basis"]].append(fact)
        for (page, basis), facts in schedules.items():
            # Rows run down the page and columns along a line. A period that does not come later starts a new schedule.
            facts.sort(key=lambda fact: fact.chosen[0].start)
            for before, fact in zip(facts, facts[1:]):
                if fact.order <= before.order:
                    continue
                if fact.fields["period_basis"] != before.fields["period_basis"]:
                    joined = False
                elif fact.fields["period_basis"] == "relative":
                    joined = before.fields["to_months"] == fact.fields["from_months"]
                else:
                    joined = before.fields["last_year"] is not None and before.fields["last_year"] + 1 == fact.fields["first_year"]
                if not joined:
                    labels = " / ".join(" ".join(one.fields["period_label"].split()) for one in (before, fact))
                    self._warn("schedule_gap", f"page {page}, {basis}: {labels}")

    def finish(self) -> CheckResult:
        for fact in self.kept["maturity_bucket"]:
            if self._is_circulante(fact):
                self._circulante_as_year(fact)
        for table, facts in self.kept.items():
            for fact in list(facts):
                factor, basis = fact.factor, "stated"
                if fact.unit_basis == "pending":
                    # The declaration of the pages, the item and the filed debt must agree, as far as each says a unit.
                    said = {factor, self.result.inferred_factor, UNIT_FACTORS.get(fact.item.unit)} - {None}
                    factor, basis = said.pop() if len(said) == 1 and (factor or self.result.inferred_factor) else None, "inferred"
                try:
                    if factor and fact.values:
                        self._check_size(fact, factor)
                    self.result.records[table].append(self._record(fact, factor, basis))
                except Rejected as rejected:
                    facts.remove(fact)
                    self._refuse(fact, rejected.reason, rejected.detail)
                    continue
                self.result.warnings += fact.warnings
                if table == "debt_line" and fact.values and factor is None:
                    self._warn("amount_without_unit", f"page {fact.item.page}: the line is kept with no amount")
        self._check_gaps()
        total = sum((record.amount_brl for record in self.result.records["debt_line"] if record.amount_brl), Decimal(0))
        if self.filed and total and not Decimal("0.5") <= total / self.filed <= Decimal("1.1"):
            self._warn("debt_lines_against_filed_debt", f"the lines add up to {total / self.filed:.2f} of the filed debt")
        self.result.drops.sort(key=lambda drop: (drop.attempt, list(TABLES).index(drop.table), drop.index))
        self.result.warnings.sort()
        return self.result


def check(replies: list[Extraction], pages: Iterable[Page], *, run_id: str, reference_date: date, reader: str,
          filed_debt: Decimal | int | None = None) -> CheckResult:
    """Check the replies of 1 run (the first answer, then the retry) against the pages that the model read."""
    checker = _Checker(pages, run_id=run_id, reference_date=reference_date, reader=reader,
                       filed_debt=None if filed_debt is None else Decimal(filed_debt))
    ends: dict[tuple[int, str], set[int]] = defaultdict(set)
    for attempt, reply in enumerate(replies, start=1):
        checker.read(reply, attempt, ends)
    return checker.finish()


def count_by_reason(drops: Iterable[Drop]) -> dict[str, int]:
    return dict(sorted(Counter(drop.reason for drop in drops).items()))
