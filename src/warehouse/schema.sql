-- Schema of the warehouse. src/warehouse/load.py fills it from JSONL files; it is never edited by hand.
-- Auto-ontology drafts its ontology from this file as DuckDB stores it: tables, columns, declared keys,
-- comments and sampled values. So each table has a primary key and each relation a declared foreign key,
-- and each table and column has a comment that gives its unit, its allowed values and the meaning of null.
-- The closed lists in the CHECKs are the Literals of records.py; tests/test_warehouse_schema.py compares them.

CREATE TABLE company (
    cd_cvm INTEGER PRIMARY KEY,
    name VARCHAR NOT NULL,
    cnpj VARCHAR CHECK (regexp_full_match(cnpj, '[0-9]{14}'))
);
COMMENT ON TABLE company IS 'A Brazilian listed company registered at the securities regulator (CVM). It files documents and owes the debt that the other tables describe.';
COMMENT ON COLUMN company.cd_cvm IS 'The CVM registration code of the company, a positive whole number. It identifies the company in every table.';
COMMENT ON COLUMN company.name IS 'The registered name of the company, as CVM publishes it.';
COMMENT ON COLUMN company.cnpj IS 'The federal tax number of the company: 14 digits, without punctuation, with its leading zeros. Null when it was not recorded.';

CREATE TABLE document (
    id_doc INTEGER PRIMARY KEY,
    cd_cvm INTEGER NOT NULL REFERENCES company (cd_cvm),
    version INTEGER NOT NULL CHECK (version >= 1),
    received DATE NOT NULL,
    doc_type VARCHAR CHECK (doc_type IN ('DFP', 'ITR', 'FRE')),
    reference_date DATE
);
COMMENT ON TABLE document IS 'One version of one filing that a company sent to CVM. A corrected filing is a new document with its own identifier and a higher version.';
COMMENT ON COLUMN document.id_doc IS 'The CVM identifier of this version of the filing, a positive whole number. Two versions of one filing have two identifiers.';
COMMENT ON COLUMN document.cd_cvm IS 'The CVM code of the company that filed the document.';
COMMENT ON COLUMN document.version IS 'The version number of the filing: 1 for the first one, then higher for each correction. Use the highest version to read the latest figures.';
COMMENT ON COLUMN document.received IS 'The date when CVM received this version, so the first date when its facts were public. The time from reference_date to this date is the availability lag.';
COMMENT ON COLUMN document.doc_type IS 'The CVM form: DFP (annual financial statements), ITR (quarterly statements) or FRE (annual reference form). Null when it was not recorded.';
COMMENT ON COLUMN document.reference_date IS 'The last day of the period that the document covers, which is the balance date of its debt amounts. Null when it was not recorded.';

CREATE TABLE page (
    id_doc INTEGER NOT NULL REFERENCES document (id_doc),
    page INTEGER NOT NULL CHECK (page >= 1),
    text_sha256 VARCHAR NOT NULL CHECK (regexp_full_match(text_sha256, '[0-9a-f]{64}')),
    text_length INTEGER NOT NULL CHECK (text_length >= 0),
    PRIMARY KEY (id_doc, page)
);
COMMENT ON TABLE page IS 'One page of a document, the place where a fact was read. The text of the page is not stored here: the page store holds it, and the hash finds it.';
COMMENT ON COLUMN page.id_doc IS 'The CVM identifier of the document that holds the page.';
COMMENT ON COLUMN page.page IS 'The position of the page in the document file, where 1 is the first page. It can differ from the number printed on the page.';
COMMENT ON COLUMN page.text_sha256 IS 'The SHA-256 hash of the page text in UTF-8, as 64 lower-case hexadecimal digits. It proves which text the facts were read from.';
COMMENT ON COLUMN page.text_length IS 'The number of characters of the page text. 0 means that the page has no text layer, for example a scanned image.';

CREATE TABLE extraction_run (
    run_id VARCHAR PRIMARY KEY,
    cd_cvm INTEGER NOT NULL REFERENCES company (cd_cvm),
    id_doc INTEGER REFERENCES document (id_doc),
    model VARCHAR NOT NULL,
    reader VARCHAR NOT NULL CHECK (reader IN ('text', 'vision')),
    prompt_version VARCHAR NOT NULL,
    started_at TIMESTAMP NOT NULL,
    status VARCHAR NOT NULL CHECK (status IN ('ok', 'no_document', 'no_sections', 'refused', 'failed')),
    cost_usd DECIMAL(12, 6) CHECK (cost_usd >= 0),
    CHECK ((id_doc IS NULL) = (status = 'no_document'))
);
COMMENT ON TABLE extraction_run IS 'One run of a language model that read one document of one company and wrote facts. Two runs can read the same document, so their facts can repeat each other.';
COMMENT ON COLUMN extraction_run.run_id IS 'The identifier of the run, given by the extraction.';
COMMENT ON COLUMN extraction_run.cd_cvm IS 'The CVM code of the company whose document was read.';
COMMENT ON COLUMN extraction_run.id_doc IS 'The CVM identifier of the document that was read. Null only when status is no_document.';
COMMENT ON COLUMN extraction_run.model IS 'The name of the language model that the run was set to use.';
COMMENT ON COLUMN extraction_run.reader IS 'How the model read the pages: text (the text layer of the PDF) or vision (images of the pages).';
COMMENT ON COLUMN extraction_run.prompt_version IS 'The version label of the instructions that the model received. Facts from two versions are not directly comparable.';
COMMENT ON COLUMN extraction_run.started_at IS 'The date and time when the run started, in UTC.';
COMMENT ON COLUMN extraction_run.status IS 'How the run ended: ok, no_document (the company has no such filing), no_sections (no relevant page, so no model call), refused (the model declined) or failed (error or cut reply).';
COMMENT ON COLUMN extraction_run.cost_usd IS 'The cost of the model calls of the run, in US dollars. 0 means that the run cost nothing; null means that the cost was not measured.';

CREATE TABLE debt_line (
    debt_line_id VARCHAR PRIMARY KEY,
    cd_cvm INTEGER NOT NULL REFERENCES company (cd_cvm),
    id_doc INTEGER NOT NULL REFERENCES document (id_doc),
    page INTEGER NOT NULL,
    run_id VARCHAR NOT NULL REFERENCES extraction_run (run_id),
    occurrence INTEGER NOT NULL CHECK (occurrence >= 1),
    indexer VARCHAR NOT NULL
        CHECK (indexer IN ('CDI', 'SELIC', 'IPCA', 'TJLP_TLP', 'USD', 'EUR', 'OTHER_FX', 'FIXED', 'OTHER')),
    currency VARCHAR CHECK (regexp_full_match(currency, '[A-Z]{3}')),
    amount_brl DECIMAL(20, 2) CHECK (amount_brl >= 0),
    amount_as_written DECIMAL(20, 6) CHECK (amount_as_written >= 0),
    unit_factor INTEGER CHECK (unit_factor IN (1, 1000, 1000000)),
    unit_basis VARCHAR CHECK (unit_basis IN ('stated', 'inferred')),
    swapped_to_cdi BOOLEAN NOT NULL,
    lender VARCHAR,
    instrument VARCHAR,
    stated_rate VARCHAR,
    quote VARCHAR NOT NULL,
    FOREIGN KEY (id_doc, page) REFERENCES page (id_doc, page),
    CHECK (amount_brl = amount_as_written * unit_factor),
    CHECK ((amount_brl IS NULL) = (amount_as_written IS NULL)
       AND (amount_brl IS NULL) = (unit_factor IS NULL)
       AND (amount_brl IS NULL) = (unit_basis IS NULL))
);
COMMENT ON TABLE debt_line IS 'One loan, financing or debenture line that a company reports in the notes to its financial statements, with its balance and its indexer. To total the debt of a company, add amount_brl for one document and one run only.';
COMMENT ON COLUMN debt_line.debt_line_id IS 'The identifier of the line, computed from its content and its source. The same fact always gets the same identifier.';
COMMENT ON COLUMN debt_line.cd_cvm IS 'The CVM code of the company that owes the debt.';
COMMENT ON COLUMN debt_line.id_doc IS 'The CVM identifier of the document that reports the line.';
COMMENT ON COLUMN debt_line.page IS 'The page of the document where the quote was read, where 1 is the first page of the file.';
COMMENT ON COLUMN debt_line.run_id IS 'The extraction run that read the line.';
COMMENT ON COLUMN debt_line.occurrence IS '1 for almost every line. 2 or more when the same page really prints the same line again, so that two equal lines both count.';
COMMENT ON COLUMN debt_line.indexer IS 'What moves the cost or the balance of the debt: CDI, SELIC, IPCA, TJLP_TLP, FIXED or OTHER for debt in reais; USD, EUR or OTHER_FX for debt in a foreign currency, whatever its rate. The line is FX debt when the indexer is USD, EUR or OTHER_FX and swapped_to_cdi is false.';
COMMENT ON COLUMN debt_line.currency IS 'The currency in which the debt is owed, as an ISO 4217 code such as BRL, USD, EUR or JPY; amounts are in reais in every case. Null only when the indexer is OTHER_FX and the document does not name the currency.';
COMMENT ON COLUMN debt_line.amount_brl IS 'The balance of the line in reais (R$ 1, not thousands), equal to amount_as_written times unit_factor. 0 is a reported balance of zero; null means that the document gives no amount for the line.';
COMMENT ON COLUMN debt_line.amount_as_written IS 'The number that the document prints for the balance, before the unit factor. Null when the document gives no amount.';
COMMENT ON COLUMN debt_line.unit_factor IS 'How many reais one unit of amount_as_written is worth: 1, 1000 or 1000000. Null when there is no amount.';
COMMENT ON COLUMN debt_line.unit_basis IS 'Where unit_factor comes from: stated (the document gives the unit) or inferred (deduced, for example from the filed total debt). Null when there is no amount.';
COMMENT ON COLUMN debt_line.swapped_to_cdi IS 'True when the document says that a swap turns the cost of the line into CDI. False when the document does not say so, which does not prove that there is no swap.';
COMMENT ON COLUMN debt_line.lender IS 'The bank or creditor, as the document names it. Null when the document names none.';
COMMENT ON COLUMN debt_line.instrument IS 'The type of debt, in the words of the document, for example debentures or bank loan. Null when the document does not say.';
COMMENT ON COLUMN debt_line.stated_rate IS 'The interest rate exactly as the document writes it, for example CDI + 1,50% a.a. Null when the document gives no rate for the line.';
COMMENT ON COLUMN debt_line.quote IS 'The table line or sentence copied from the page exactly as written, in Portuguese. It is the evidence of the fact.';

CREATE TABLE maturity_bucket (
    maturity_bucket_id VARCHAR PRIMARY KEY,
    cd_cvm INTEGER NOT NULL REFERENCES company (cd_cvm),
    id_doc INTEGER NOT NULL REFERENCES document (id_doc),
    page INTEGER NOT NULL,
    run_id VARCHAR NOT NULL REFERENCES extraction_run (run_id),
    occurrence INTEGER NOT NULL CHECK (occurrence >= 1),
    period_label VARCHAR NOT NULL,
    first_year INTEGER NOT NULL CHECK (first_year BETWEEN 1990 AND 2200),
    last_year INTEGER CHECK (last_year BETWEEN 1990 AND 2200),
    amount_brl DECIMAL(20, 2) NOT NULL CHECK (amount_brl >= 0),
    amount_as_written DECIMAL(20, 6) NOT NULL CHECK (amount_as_written >= 0),
    unit_factor INTEGER NOT NULL CHECK (unit_factor IN (1, 1000, 1000000)),
    unit_basis VARCHAR NOT NULL CHECK (unit_basis IN ('stated', 'inferred')),
    quote VARCHAR NOT NULL,
    FOREIGN KEY (id_doc, page) REFERENCES page (id_doc, page),
    CHECK (last_year >= first_year),
    CHECK (amount_brl = amount_as_written * unit_factor)
);
COMMENT ON TABLE maturity_bucket IS 'The part of the debt of a company that falls due in one year or range of years, from the maturity schedule in the notes. It splits by due date the same debt that debt_line splits by indexer, so never add the two tables together.';
COMMENT ON COLUMN maturity_bucket.maturity_bucket_id IS 'The identifier of the bucket, computed from its content and its source. The same fact always gets the same identifier.';
COMMENT ON COLUMN maturity_bucket.cd_cvm IS 'The CVM code of the company that owes the debt.';
COMMENT ON COLUMN maturity_bucket.id_doc IS 'The CVM identifier of the document that reports the schedule.';
COMMENT ON COLUMN maturity_bucket.page IS 'The page of the document where the quote was read, where 1 is the first page of the file.';
COMMENT ON COLUMN maturity_bucket.run_id IS 'The extraction run that read the bucket. Add buckets of one document and one run only.';
COMMENT ON COLUMN maturity_bucket.occurrence IS '1 for almost every bucket. 2 or more when the same page really prints the same line again, so that two equal lines both count.';
COMMENT ON COLUMN maturity_bucket.period_label IS 'The period exactly as the document writes it, for example 2026 or 2031 em diante.';
COMMENT ON COLUMN maturity_bucket.first_year IS 'The first calendar year in which this part of the debt falls due, for example 2031 for 2031 em diante.';
COMMENT ON COLUMN maturity_bucket.last_year IS 'The last calendar year of the period, equal to first_year for a single year. Null when the period has no end, as in 2031 em diante.';
COMMENT ON COLUMN maturity_bucket.amount_brl IS 'The amount that falls due in the period, in reais (R$ 1, not thousands), equal to amount_as_written times unit_factor. 0 means that nothing falls due in the period.';
COMMENT ON COLUMN maturity_bucket.amount_as_written IS 'The number that the document prints for the amount, before the unit factor.';
COMMENT ON COLUMN maturity_bucket.unit_factor IS 'How many reais one unit of amount_as_written is worth: 1, 1000 or 1000000.';
COMMENT ON COLUMN maturity_bucket.unit_basis IS 'Where unit_factor comes from: stated (the document gives the unit) or inferred (deduced, for example from the filed total debt).';
COMMENT ON COLUMN maturity_bucket.quote IS 'The table line or sentence copied from the page exactly as written, in Portuguese. It is the evidence of the fact.';

CREATE TABLE covenant (
    covenant_id VARCHAR PRIMARY KEY,
    cd_cvm INTEGER NOT NULL REFERENCES company (cd_cvm),
    id_doc INTEGER NOT NULL REFERENCES document (id_doc),
    page INTEGER NOT NULL,
    run_id VARCHAR NOT NULL REFERENCES extraction_run (run_id),
    occurrence INTEGER NOT NULL CHECK (occurrence >= 1),
    metric VARCHAR NOT NULL
        CHECK (metric IN ('net_debt_to_ebitda', 'ebitda_to_interest', 'current_ratio', 'debt_to_equity', 'other')),
    metric_as_written VARCHAR NOT NULL,
    comparator VARCHAR NOT NULL CHECK (comparator IN ('<=', '<', '>=', '>')),
    threshold DECIMAL(18, 6) NOT NULL,
    current_level DECIMAL(18, 6),
    level_unit VARCHAR NOT NULL CHECK (level_unit IN ('times', 'percent')),
    test_frequency VARCHAR NOT NULL
        CHECK (test_frequency IN ('monthly', 'quarterly', 'semiannual', 'annual', 'other', 'not_stated')),
    instrument VARCHAR,
    compliance_status VARCHAR NOT NULL
        CHECK (compliance_status IN ('complied', 'breached', 'waived', 'not_stated')),
    quote VARCHAR NOT NULL,
    FOREIGN KEY (id_doc, page) REFERENCES page (id_doc, page)
);
COMMENT ON TABLE covenant IS 'A financial ratio that a company promised its creditors to keep above or below a limit. A breach can let the creditors demand early payment, but it is not in itself a credit event.';
COMMENT ON COLUMN covenant.covenant_id IS 'The identifier of the covenant, computed from its content and its source. The same fact always gets the same identifier.';
COMMENT ON COLUMN covenant.cd_cvm IS 'The CVM code of the company that must respect the covenant.';
COMMENT ON COLUMN covenant.id_doc IS 'The CVM identifier of the document that reports the covenant.';
COMMENT ON COLUMN covenant.page IS 'The page of the document where the quote was read, where 1 is the first page of the file.';
COMMENT ON COLUMN covenant.run_id IS 'The extraction run that read the covenant.';
COMMENT ON COLUMN covenant.occurrence IS '1 for almost every covenant. 2 or more when the same page really prints the same line again, so that two equal lines both count.';
COMMENT ON COLUMN covenant.metric IS 'The ratio that is tested: net_debt_to_ebitda, ebitda_to_interest, current_ratio, debt_to_equity, or other for any different ratio, which metric_as_written then names.';
COMMENT ON COLUMN covenant.metric_as_written IS 'The name of the ratio exactly as the document writes it, for example Dívida Líquida/EBITDA Ajustado. Definitions differ between contracts.';
COMMENT ON COLUMN covenant.comparator IS 'How the ratio must stand against the threshold for the company to comply: <=, <, >= or >. For example <= with a threshold of 3.5 means at most 3.5.';
COMMENT ON COLUMN covenant.threshold IS 'The limit of the ratio, in the unit that level_unit gives.';
COMMENT ON COLUMN covenant.current_level IS 'The level of the ratio that the company reports in the document, in the unit that level_unit gives; it can be negative, for example with net cash. Null when the document does not state it.';
COMMENT ON COLUMN covenant.level_unit IS 'The unit of threshold and current_level: times (3.5 means 3.5 to 1) or percent (60 means 60 %).';
COMMENT ON COLUMN covenant.test_frequency IS 'How often the ratio is tested: monthly, quarterly, semiannual, annual, other, or not_stated when the document does not say.';
COMMENT ON COLUMN covenant.instrument IS 'The debt that carries the covenant, in the words of the document, for example 5ª emissão de debêntures. Null when the document does not tie the covenant to a named debt.';
COMMENT ON COLUMN covenant.compliance_status IS 'What the document says about compliance: complied, breached, waived (the creditors accepted a breach) or not_stated. It is never deduced from current_level.';
COMMENT ON COLUMN covenant.quote IS 'The table line or sentence copied from the page exactly as written, in Portuguese. It is the evidence of the fact.';
