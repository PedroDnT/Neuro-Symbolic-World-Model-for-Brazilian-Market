-- Schema of the linked store: the first draft of the ontology, with the keys of SILO-BZ (CNPJ, CVM code, asset code).
-- src/linked/load.py fills it from JSONL files. The same text runs in DuckDB and in Postgres 16, so it uses only
-- what both have: TEXT, NUMERIC, DATE, BOOLEAN, CHECK, UNIQUE, and ~ with a pattern anchored at both ends.
--
-- Entities: company, provider, instrument, document, page. Relations: company_control, service, instrument.issuer_cnpj.
-- Facts: covenant_test, rating_claim, audit_opinion, and debt_line, maturity_bucket, covenant of src/warehouse.
--
-- Each table has 1 named UNIQUE constraint, uq_<table>, that the upsert uses. It is on the natural key. Where a part
-- of the natural key can be null, a UNIQUE would let the row in twice, so the key is a hash of these parts
-- (natural_key in records.py): the same fact of the same source always has the same key.
--
-- Evidence, on each relation and fact, is 1 of 2 forms: document (source, source_id, version) + page + quote for a
-- text, or source_file + row_key for a table. A row of a table can also name the document that it belongs to.

CREATE TABLE IF NOT EXISTS company (
    cnpj TEXT NOT NULL,
    name TEXT NOT NULL,
    cd_cvm INTEGER,
    CONSTRAINT uq_company UNIQUE (cnpj),
    CONSTRAINT uq_company_cd_cvm UNIQUE (cd_cvm),
    CONSTRAINT ck_company_cnpj CHECK (cnpj ~ '^[0-9]{14}$'),
    CONSTRAINT ck_company_cd_cvm CHECK (cd_cvm >= 1)
);
COMMENT ON TABLE company IS 'A company, listed or not. Its key is the federal tax number (CNPJ). A company with no valid CNPJ is not in the store.';
COMMENT ON COLUMN company.cnpj IS 'The federal tax number: 14 digits, with leading zeros and no punctuation. The loader has checked its 2 check digits.';
COMMENT ON COLUMN company.name IS 'The name of the company as the first source that was loaded prints it. It is a label and never a key.';
COMMENT ON COLUMN company.cd_cvm IS 'The registration code at the securities regulator (CVM). Null when the company has none or the source does not give it.';

CREATE TABLE IF NOT EXISTS provider (
    provider_key TEXT NOT NULL,
    cnpj TEXT,
    name TEXT NOT NULL,
    CONSTRAINT uq_provider UNIQUE (provider_key),
    CONSTRAINT ck_provider_cnpj CHECK (cnpj ~ '^[0-9]{14}$'),
    CONSTRAINT ck_provider_key
        CHECK (provider_key = CASE WHEN cnpj IS NULL THEN 'name:' || name ELSE 'cnpj:' || cnpj END)
);
COMMENT ON TABLE provider IS 'A firm that serves a company or an instrument: a trustee, an auditor or a rating agency. A firm known only by its printed name is not linked to any other row with a similar name.';
COMMENT ON COLUMN provider.provider_key IS 'cnpj: and the CNPJ when it is known, else name: and the printed name.';
COMMENT ON COLUMN provider.cnpj IS 'The federal tax number of the firm, 14 digits. Null when the source prints none or a bad one.';
COMMENT ON COLUMN provider.name IS 'The name of the firm as the source prints it.';

CREATE TABLE IF NOT EXISTS document (
    source TEXT NOT NULL,
    source_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    doc_type TEXT NOT NULL,
    company_cnpj TEXT,
    reference_date DATE,
    received DATE,
    url TEXT,
    file_sha256 TEXT,
    CONSTRAINT uq_document UNIQUE (source, source_id, version),
    CONSTRAINT fk_document_company FOREIGN KEY (company_cnpj) REFERENCES company (cnpj),
    CONSTRAINT ck_document_source CHECK (source ~ '^[a-z0-9_]+$'),
    CONSTRAINT ck_document_version CHECK (version >= 1),
    CONSTRAINT ck_document_file_sha256 CHECK (file_sha256 ~ '^[0-9a-f]{64}$')
);
COMMENT ON TABLE document IS 'One version of one document that a source publishes. The file itself is not in the store.';
COMMENT ON COLUMN document.source IS 'The register that gave source_id, in lower case. cvm_enet is the document system of CVM, where source_id is the sequential number of the document.';
COMMENT ON COLUMN document.source_id IS 'The identifier of the document in the source, as text.';
COMMENT ON COLUMN document.version IS 'The version number in the source. 1 when the source has no versions.';
COMMENT ON COLUMN document.doc_type IS 'The type of the document in the words of the source, for example DFP or FRE.';
COMMENT ON COLUMN document.company_cnpj IS 'The company that the register names for the document. Null when the source gives no valid CNPJ.';
COMMENT ON COLUMN document.reference_date IS 'The last day of the period that the document covers. Null when it was not recorded.';
COMMENT ON COLUMN document.received IS 'The date when the source received or published this version. Null when it was not recorded.';
COMMENT ON COLUMN document.url IS 'The address of the file. Null when it was not recorded.';
COMMENT ON COLUMN document.file_sha256 IS 'The SHA-256 hash of the file, 64 lower-case hexadecimal digits. Null when the file was not fetched or its hash was not recorded.';

CREATE TABLE IF NOT EXISTS page (
    source TEXT NOT NULL,
    source_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    page INTEGER NOT NULL,
    text_sha256 TEXT NOT NULL,
    text_length INTEGER NOT NULL,
    CONSTRAINT uq_page UNIQUE (source, source_id, version, page),
    CONSTRAINT fk_page_document FOREIGN KEY (source, source_id, version)
        REFERENCES document (source, source_id, version),
    CONSTRAINT ck_page_page CHECK (page >= 1),
    CONSTRAINT ck_page_text_sha256 CHECK (text_sha256 ~ '^[0-9a-f]{64}$'),
    CONSTRAINT ck_page_text_length CHECK (text_length >= 0)
);
COMMENT ON TABLE page IS 'One page of a document, the place where a fact was read. The text is not here: the hash finds it in the page store.';
COMMENT ON COLUMN page.source IS 'The register that names the document.';
COMMENT ON COLUMN page.source_id IS 'The identifier of the document in the source.';
COMMENT ON COLUMN page.version IS 'The version of the document.';
COMMENT ON COLUMN page.page IS 'The position of the page in the file, where 1 is the first page. It can differ from the printed number.';
COMMENT ON COLUMN page.text_sha256 IS 'The SHA-256 hash of the page text in UTF-8, 64 lower-case hexadecimal digits.';
COMMENT ON COLUMN page.text_length IS 'The number of characters of the page text. 0 means that the page has no text layer.';

CREATE TABLE IF NOT EXISTS instrument (
    asset_code TEXT NOT NULL,
    issuer_cnpj TEXT,
    isin TEXT,
    issue TEXT,
    series TEXT,
    source TEXT,
    source_id TEXT,
    version INTEGER,
    page INTEGER,
    quote TEXT,
    source_file TEXT,
    row_key TEXT,
    reader TEXT NOT NULL,
    reader_version TEXT NOT NULL,
    CONSTRAINT uq_instrument UNIQUE (asset_code),
    CONSTRAINT fk_instrument_issuer FOREIGN KEY (issuer_cnpj) REFERENCES company (cnpj),
    CONSTRAINT ck_instrument_asset_code CHECK (asset_code ~ '^([A-Z0-9]{4,10}|[A-Z][A-Z0-9]{10})$'),
    CONSTRAINT ck_instrument_isin CHECK (isin ~ '^[A-Z]{2}[A-Z0-9]{9}[0-9]$'),
    CONSTRAINT fk_instrument_document FOREIGN KEY (source, source_id, version)
        REFERENCES document (source, source_id, version),
    CONSTRAINT fk_instrument_page FOREIGN KEY (source, source_id, version, page)
        REFERENCES page (source, source_id, version, page),
    CONSTRAINT ck_instrument_document
        CHECK ((source IS NULL) = (source_id IS NULL) AND (source IS NULL) = (version IS NULL)),
    CONSTRAINT ck_instrument_quote CHECK (length(quote) <= 300),
    CONSTRAINT ck_instrument_evidence CHECK (
        (source IS NOT NULL AND page IS NOT NULL AND quote IS NOT NULL AND source_file IS NULL AND row_key IS NULL)
        OR (page IS NULL AND quote IS NULL AND source_file IS NOT NULL AND row_key IS NOT NULL))
);
COMMENT ON TABLE instrument IS 'A security that a company issues, such as one series of a debenture. issuer_cnpj is the relation: company issues instrument.';
COMMENT ON COLUMN instrument.asset_code IS 'The code of the security at the registrar, in capital letters, for example the code of a debenture series.';
COMMENT ON COLUMN instrument.issuer_cnpj IS 'The company that issued the security. Null when no source gives a valid CNPJ. A CNPJ found in the text can be the one of a guarantor, so it is not used.';
COMMENT ON COLUMN instrument.isin IS 'The international code of the security, 12 characters. Null when it is not printed.';
COMMENT ON COLUMN instrument.issue IS 'The number of the issue as printed. Null when it is not printed.';
COMMENT ON COLUMN instrument.series IS 'The number or name of the series as printed. Null when it is not printed.';
COMMENT ON COLUMN instrument.source IS 'Evidence: the register that names the document. Null when the evidence is a row of a table that names no document.';
COMMENT ON COLUMN instrument.source_id IS 'Evidence: the identifier of the document in that register. Null together with source.';
COMMENT ON COLUMN instrument.version IS 'Evidence: the version of the document. Null together with source.';
COMMENT ON COLUMN instrument.page IS 'Evidence: the page of the document with the quote, where 1 is the first page of the file. Null when there is no quote.';
COMMENT ON COLUMN instrument.quote IS 'Evidence: the words of the page, copied exactly, at most 300 characters. Null when the evidence is a row of a table.';
COMMENT ON COLUMN instrument.source_file IS 'Evidence: the name of the published table that holds the row, for example a CSV file inside its ZIP. Null when the evidence is a quote.';
COMMENT ON COLUMN instrument.row_key IS 'Evidence: the values that find the row in source_file. Null together with source_file.';
COMMENT ON COLUMN instrument.reader IS 'The program or model that read the row.';
COMMENT ON COLUMN instrument.reader_version IS 'The version of the reader. Rows of two versions are not directly comparable.';

CREATE TABLE IF NOT EXISTS company_control (
    parent_cnpj TEXT NOT NULL,
    child_cnpj TEXT NOT NULL,
    reference_date DATE NOT NULL,
    stake_percent NUMERIC(11, 8),
    source TEXT,
    source_id TEXT,
    version INTEGER,
    page INTEGER,
    quote TEXT,
    source_file TEXT,
    row_key TEXT,
    reader TEXT NOT NULL,
    reader_version TEXT NOT NULL,
    CONSTRAINT uq_company_control UNIQUE (parent_cnpj, child_cnpj, reference_date),
    CONSTRAINT fk_company_control_parent FOREIGN KEY (parent_cnpj) REFERENCES company (cnpj),
    CONSTRAINT fk_company_control_child FOREIGN KEY (child_cnpj) REFERENCES company (cnpj),
    CONSTRAINT ck_company_control_ends CHECK (parent_cnpj <> child_cnpj),
    CONSTRAINT ck_company_control_stake CHECK (stake_percent BETWEEN 0 AND 100),
    CONSTRAINT fk_company_control_document FOREIGN KEY (source, source_id, version)
        REFERENCES document (source, source_id, version),
    CONSTRAINT fk_company_control_page FOREIGN KEY (source, source_id, version, page)
        REFERENCES page (source, source_id, version, page),
    CONSTRAINT ck_company_control_document
        CHECK ((source IS NULL) = (source_id IS NULL) AND (source IS NULL) = (version IS NULL)),
    CONSTRAINT ck_company_control_quote CHECK (length(quote) <= 300),
    CONSTRAINT ck_company_control_evidence CHECK (
        (source IS NOT NULL AND page IS NOT NULL AND quote IS NOT NULL AND source_file IS NULL AND row_key IS NULL)
        OR (page IS NULL AND quote IS NULL AND source_file IS NOT NULL AND row_key IS NOT NULL))
);
COMMENT ON TABLE company_control IS 'Relation: a company holds a stake in another company, as the parent reports it. A stake is not always control: read stake_percent.';
COMMENT ON COLUMN company_control.parent_cnpj IS 'The company that holds the stake.';
COMMENT ON COLUMN company_control.child_cnpj IS 'The company in which the stake is held.';
COMMENT ON COLUMN company_control.reference_date IS 'The date for which the source reports the stake.';
COMMENT ON COLUMN company_control.stake_percent IS 'The stake in percent, from 0 to 100. Null when the source gives none.';
COMMENT ON COLUMN company_control.source IS 'Evidence: the register that names the document. Null when the evidence is a row of a table that names no document.';
COMMENT ON COLUMN company_control.source_id IS 'Evidence: the identifier of the document in that register. Null together with source.';
COMMENT ON COLUMN company_control.version IS 'Evidence: the version of the document. Null together with source.';
COMMENT ON COLUMN company_control.page IS 'Evidence: the page of the document with the quote, where 1 is the first page of the file. Null when there is no quote.';
COMMENT ON COLUMN company_control.quote IS 'Evidence: the words of the page, copied exactly, at most 300 characters. Null when the evidence is a row of a table.';
COMMENT ON COLUMN company_control.source_file IS 'Evidence: the name of the published table that holds the row, for example a CSV file inside its ZIP. Null when the evidence is a quote.';
COMMENT ON COLUMN company_control.row_key IS 'Evidence: the values that find the row in source_file. Null together with source_file.';
COMMENT ON COLUMN company_control.reader IS 'The program or model that read the row.';
COMMENT ON COLUMN company_control.reader_version IS 'The version of the reader. Rows of two versions are not directly comparable.';

CREATE TABLE IF NOT EXISTS service (
    service_key TEXT NOT NULL,
    provider_key TEXT NOT NULL,
    asset_code TEXT,
    company_cnpj TEXT,
    role TEXT NOT NULL,
    start_date DATE,
    end_date DATE,
    reference_date DATE,
    source TEXT,
    source_id TEXT,
    version INTEGER,
    page INTEGER,
    quote TEXT,
    source_file TEXT,
    row_key TEXT,
    reader TEXT NOT NULL,
    reader_version TEXT NOT NULL,
    CONSTRAINT uq_service UNIQUE (service_key),
    CONSTRAINT fk_service_provider FOREIGN KEY (provider_key) REFERENCES provider (provider_key),
    CONSTRAINT fk_service_instrument FOREIGN KEY (asset_code) REFERENCES instrument (asset_code),
    CONSTRAINT fk_service_company FOREIGN KEY (company_cnpj) REFERENCES company (cnpj),
    CONSTRAINT ck_service_subject CHECK ((asset_code IS NULL) <> (company_cnpj IS NULL)),
    CONSTRAINT ck_service_role CHECK (role IN ('trustee', 'auditor', 'rating_agency')),
    CONSTRAINT ck_service_period CHECK (end_date >= start_date),
    CONSTRAINT fk_service_document FOREIGN KEY (source, source_id, version)
        REFERENCES document (source, source_id, version),
    CONSTRAINT fk_service_page FOREIGN KEY (source, source_id, version, page)
        REFERENCES page (source, source_id, version, page),
    CONSTRAINT ck_service_document
        CHECK ((source IS NULL) = (source_id IS NULL) AND (source IS NULL) = (version IS NULL)),
    CONSTRAINT ck_service_quote CHECK (length(quote) <= 300),
    CONSTRAINT ck_service_evidence CHECK (
        (source IS NOT NULL AND page IS NOT NULL AND quote IS NOT NULL AND source_file IS NULL AND row_key IS NULL)
        OR (page IS NULL AND quote IS NULL AND source_file IS NOT NULL AND row_key IS NOT NULL))
);
COMMENT ON TABLE service IS 'Relation: a provider serves a company or an instrument in a role.';
COMMENT ON COLUMN service.service_key IS 'The natural key as a hash of its parts: provider_key, asset_code, company_cnpj, role, start_date, reference_date.';
COMMENT ON COLUMN service.provider_key IS 'The firm that gives the service.';
COMMENT ON COLUMN service.asset_code IS 'The instrument that the provider serves. Null when the row is about a company as a whole or when the document prints no code.';
COMMENT ON COLUMN service.company_cnpj IS 'The company that the provider serves, when no instrument is named. Null when asset_code is given: the issuer is then instrument.issuer_cnpj.';
COMMENT ON COLUMN service.role IS 'The service: trustee (agente fiduciário), auditor (independent auditor) or rating_agency.';
COMMENT ON COLUMN service.start_date IS 'The first day of the service. Null when the source does not give it.';
COMMENT ON COLUMN service.end_date IS 'The last day of the service. Null when the source gives none, which does not prove that the service goes on.';
COMMENT ON COLUMN service.reference_date IS 'The date for which the source reports the service. Null when the source does not give it.';
COMMENT ON COLUMN service.source IS 'Evidence: the register that names the document. Null when the evidence is a row of a table that names no document.';
COMMENT ON COLUMN service.source_id IS 'Evidence: the identifier of the document in that register. Null together with source.';
COMMENT ON COLUMN service.version IS 'Evidence: the version of the document. Null together with source.';
COMMENT ON COLUMN service.page IS 'Evidence: the page of the document with the quote, where 1 is the first page of the file. Null when there is no quote.';
COMMENT ON COLUMN service.quote IS 'Evidence: the words of the page, copied exactly, at most 300 characters. Null when the evidence is a row of a table.';
COMMENT ON COLUMN service.source_file IS 'Evidence: the name of the published table that holds the row, for example a CSV file inside its ZIP. Null when the evidence is a quote.';
COMMENT ON COLUMN service.row_key IS 'Evidence: the values that find the row in source_file. Null together with source_file.';
COMMENT ON COLUMN service.reader IS 'The program or model that read the row.';
COMMENT ON COLUMN service.reader_version IS 'The version of the reader. Rows of two versions are not directly comparable.';

CREATE TABLE IF NOT EXISTS covenant_test (
    covenant_test_key TEXT NOT NULL,
    asset_code TEXT,
    company_cnpj TEXT,
    state TEXT NOT NULL,
    metric TEXT,
    metric_as_written TEXT,
    comparator TEXT,
    limit_value NUMERIC(18, 6),
    level NUMERIC(18, 6),
    level_unit TEXT,
    period_end DATE,
    result_as_printed TEXT,
    breach_condition TEXT,
    index_owner TEXT,
    occurrence INTEGER NOT NULL,
    source TEXT,
    source_id TEXT,
    version INTEGER,
    page INTEGER,
    quote TEXT,
    source_file TEXT,
    row_key TEXT,
    reader TEXT NOT NULL,
    reader_version TEXT NOT NULL,
    CONSTRAINT uq_covenant_test UNIQUE (covenant_test_key),
    CONSTRAINT fk_covenant_test_instrument FOREIGN KEY (asset_code) REFERENCES instrument (asset_code),
    CONSTRAINT fk_covenant_test_company FOREIGN KEY (company_cnpj) REFERENCES company (cnpj),
    CONSTRAINT ck_covenant_test_subject CHECK ((asset_code IS NULL) <> (company_cnpj IS NULL)),
    CONSTRAINT ck_covenant_test_state
        CHECK (state IN ('read', 'no_covenant', 'not_in_document', 'not_received', 'unknown_layout')),
    CONSTRAINT ck_covenant_test_metric
        CHECK (metric IN ('net_debt_to_ebitda', 'ebitda_to_interest', 'current_ratio', 'debt_to_equity',
        'equity', 'cash', 'other')),
    CONSTRAINT ck_covenant_test_comparator CHECK (comparator IN ('<=', '<', '>=', '>', 'not_stated')),
    CONSTRAINT ck_covenant_test_level_unit CHECK (level_unit IN ('times', 'percent', 'reais')),
    CONSTRAINT ck_covenant_test_index_owner CHECK (index_owner IN ('issuer', 'guarantor', 'not_stated')),
    CONSTRAINT ck_covenant_test_names
        CHECK ((metric IS NULL) = (metric_as_written IS NULL) AND (metric IS NULL) = (index_owner IS NULL)),
    CONSTRAINT ck_covenant_test_numbers CHECK ((limit_value IS NULL) = (comparator IS NULL)
        AND (limit_value IS NULL AND level IS NULL) = (level_unit IS NULL)
        AND (metric IS NOT NULL OR level_unit IS NULL)),
    CONSTRAINT ck_covenant_test_read CHECK (state <> 'read' OR level_unit IS NOT NULL),
    CONSTRAINT ck_covenant_test_not_received CHECK (state <> 'not_received' OR level IS NULL),
    CONSTRAINT ck_covenant_test_absent CHECK (state IN ('read', 'not_received')
        OR (metric IS NULL AND result_as_printed IS NULL AND breach_condition IS NULL)),
    CONSTRAINT ck_covenant_test_breach_condition CHECK (length(breach_condition) <= 300),
    CONSTRAINT ck_covenant_test_occurrence CHECK (occurrence >= 1),
    CONSTRAINT fk_covenant_test_document FOREIGN KEY (source, source_id, version)
        REFERENCES document (source, source_id, version),
    CONSTRAINT fk_covenant_test_page FOREIGN KEY (source, source_id, version, page)
        REFERENCES page (source, source_id, version, page),
    CONSTRAINT ck_covenant_test_document
        CHECK ((source IS NULL) = (source_id IS NULL) AND (source IS NULL) = (version IS NULL)),
    CONSTRAINT ck_covenant_test_quote CHECK (length(quote) <= 300),
    CONSTRAINT ck_covenant_test_evidence CHECK (
        (source IS NOT NULL AND page IS NOT NULL AND quote IS NOT NULL AND source_file IS NULL AND row_key IS NULL)
        OR (page IS NULL AND quote IS NULL AND source_file IS NOT NULL AND row_key IS NOT NULL)
        OR (state IN ('not_in_document', 'unknown_layout') AND source IS NOT NULL AND page IS NULL AND quote IS NULL
            AND source_file IS NULL AND row_key IS NULL))
);
COMMENT ON TABLE covenant_test IS 'One test of a financial covenant as a document reports it: the limit, the measured level and the result. A row can also say that there is no such fact, and why: read state first.';
COMMENT ON COLUMN covenant_test.covenant_test_key IS 'The natural key as a hash of its parts: the document or table row, asset_code, company_cnpj, metric_as_written, period_end, index_owner, occurrence.';
COMMENT ON COLUMN covenant_test.asset_code IS 'The instrument that must respect the covenant. Null when the row is about a company as a whole or when the document prints no code.';
COMMENT ON COLUMN covenant_test.company_cnpj IS 'The company that must respect the covenant, when no instrument is named. Null when asset_code is given: the issuer is then instrument.issuer_cnpj.';
COMMENT ON COLUMN covenant_test.state IS 'read (the row has a limit or a level), no_covenant (the document says that there is none), not_in_document (the document does not speak of it), not_received (the document says that the figures had not arrived) or unknown_layout (the reader does not know the document). Only read gives a test.';
COMMENT ON COLUMN covenant_test.metric IS 'What is tested: net_debt_to_ebitda, ebitda_to_interest, current_ratio, debt_to_equity, equity, cash, or other, which metric_as_written then names. Null when no metric was read.';
COMMENT ON COLUMN covenant_test.metric_as_written IS 'The name of the metric exactly as printed. Definitions differ between contracts. Null together with metric.';
COMMENT ON COLUMN covenant_test.comparator IS 'How the level must stand against the limit to comply: <=, <, >=, > or not_stated. Never assume a direction for not_stated. Null when no limit was read.';
COMMENT ON COLUMN covenant_test.limit_value IS 'The limit, in level_unit. Null when none was read.';
COMMENT ON COLUMN covenant_test.level IS 'The measured level, in level_unit; it can be negative. Null when none was read.';
COMMENT ON COLUMN covenant_test.level_unit IS 'The unit of limit_value and level: times (3.5 means 3.5 to 1), percent, or reais (R$ 1, not thousands). Null when both are null.';
COMMENT ON COLUMN covenant_test.period_end IS 'The last day of the period that was tested. Null when it is not printed.';
COMMENT ON COLUMN covenant_test.result_as_printed IS 'The result in the words of the document, for example Atendido. It is never computed. Null when none is printed.';
COMMENT ON COLUMN covenant_test.breach_condition IS 'A quote, at most 300 characters, of the condition that makes a breach a default event. Null when it was not read.';
COMMENT ON COLUMN covenant_test.index_owner IS 'Whose figures are tested: issuer, guarantor, or not_stated when the document does not say. Null when no metric was read.';
COMMENT ON COLUMN covenant_test.occurrence IS '1 for almost every row. 2 or more when the same source really prints another row with the same key.';
COMMENT ON COLUMN covenant_test.source IS 'Evidence: the register that names the document. Null when the evidence is a row of a table that names no document.';
COMMENT ON COLUMN covenant_test.source_id IS 'Evidence: the identifier of the document in that register. Null together with source.';
COMMENT ON COLUMN covenant_test.version IS 'Evidence: the version of the document. Null together with source.';
COMMENT ON COLUMN covenant_test.page IS 'Evidence: the page of the document with the quote, where 1 is the first page of the file. Null when there is no quote.';
COMMENT ON COLUMN covenant_test.quote IS 'Evidence: the words of the page, copied exactly, at most 300 characters. Null when the evidence is a row of a table, or a state that says that the document has no such statement.';
COMMENT ON COLUMN covenant_test.source_file IS 'Evidence: the name of the published table that holds the row, for example a CSV file inside its ZIP. Null when the evidence is a quote.';
COMMENT ON COLUMN covenant_test.row_key IS 'Evidence: the values that find the row in source_file. Null together with source_file.';
COMMENT ON COLUMN covenant_test.reader IS 'The program or model that read the row.';
COMMENT ON COLUMN covenant_test.reader_version IS 'The version of the reader. Rows of two versions are not directly comparable.';

CREATE TABLE IF NOT EXISTS rating_claim (
    rating_claim_key TEXT NOT NULL,
    asset_code TEXT,
    company_cnpj TEXT,
    state TEXT NOT NULL,
    agency_key TEXT,
    grade TEXT,
    rating_date DATE,
    occurrence INTEGER NOT NULL,
    source TEXT,
    source_id TEXT,
    version INTEGER,
    page INTEGER,
    quote TEXT,
    source_file TEXT,
    row_key TEXT,
    reader TEXT NOT NULL,
    reader_version TEXT NOT NULL,
    CONSTRAINT uq_rating_claim UNIQUE (rating_claim_key),
    CONSTRAINT fk_rating_claim_agency FOREIGN KEY (agency_key) REFERENCES provider (provider_key),
    CONSTRAINT fk_rating_claim_instrument FOREIGN KEY (asset_code) REFERENCES instrument (asset_code),
    CONSTRAINT fk_rating_claim_company FOREIGN KEY (company_cnpj) REFERENCES company (cnpj),
    CONSTRAINT ck_rating_claim_subject CHECK ((asset_code IS NULL) <> (company_cnpj IS NULL)),
    CONSTRAINT ck_rating_claim_state CHECK (state IN ('read', 'no_rating', 'not_stated', 'unknown_layout')),
    CONSTRAINT ck_rating_claim_read CHECK ((state = 'read') = (grade IS NOT NULL)
        AND (state = 'read' OR (agency_key IS NULL AND rating_date IS NULL))),
    CONSTRAINT ck_rating_claim_grade CHECK (length(grade) <= 30),
    CONSTRAINT ck_rating_claim_occurrence CHECK (occurrence >= 1),
    CONSTRAINT fk_rating_claim_document FOREIGN KEY (source, source_id, version)
        REFERENCES document (source, source_id, version),
    CONSTRAINT fk_rating_claim_page FOREIGN KEY (source, source_id, version, page)
        REFERENCES page (source, source_id, version, page),
    CONSTRAINT ck_rating_claim_document
        CHECK ((source IS NULL) = (source_id IS NULL) AND (source IS NULL) = (version IS NULL)),
    CONSTRAINT ck_rating_claim_quote CHECK (length(quote) <= 300),
    CONSTRAINT ck_rating_claim_evidence CHECK (
        (source IS NOT NULL AND page IS NOT NULL AND quote IS NOT NULL AND source_file IS NULL AND row_key IS NULL)
        OR (page IS NULL AND quote IS NULL AND source_file IS NOT NULL AND row_key IS NOT NULL)
        OR (state IN ('not_stated', 'unknown_layout') AND source IS NOT NULL AND page IS NULL AND quote IS NULL
            AND source_file IS NULL AND row_key IS NULL))
);
COMMENT ON TABLE rating_claim IS 'A short claim that a document makes about a credit rating: the grade, the agency and the date. The text of a rating agency is never stored.';
COMMENT ON COLUMN rating_claim.rating_claim_key IS 'The natural key as a hash of its parts: the document or table row, asset_code, company_cnpj, agency_key, rating_date, occurrence.';
COMMENT ON COLUMN rating_claim.asset_code IS 'The instrument that has the rating. Null when the row is about a company as a whole or when the document prints no code.';
COMMENT ON COLUMN rating_claim.company_cnpj IS 'The company that has the rating, when no instrument is named. Null when asset_code is given: the issuer is then instrument.issuer_cnpj.';
COMMENT ON COLUMN rating_claim.state IS 'read (the row has a grade), no_rating (the document says that there is none), not_stated (the document does not speak of it) or unknown_layout (the reader does not know the document).';
COMMENT ON COLUMN rating_claim.agency_key IS 'The rating agency. Null when the document does not name it or there is no grade.';
COMMENT ON COLUMN rating_claim.grade IS 'The grade exactly as printed, at most 30 characters, for example brAAA or AAA(bra). Agencies and scales differ, so never compare it as text. Null when state is not read.';
COMMENT ON COLUMN rating_claim.rating_date IS 'The date of the rating. Null when it is not printed.';
COMMENT ON COLUMN rating_claim.occurrence IS '1 for almost every row. 2 or more when the same source really prints another row with the same key.';
COMMENT ON COLUMN rating_claim.source IS 'Evidence: the register that names the document. Null when the evidence is a row of a table that names no document.';
COMMENT ON COLUMN rating_claim.source_id IS 'Evidence: the identifier of the document in that register. Null together with source.';
COMMENT ON COLUMN rating_claim.version IS 'Evidence: the version of the document. Null together with source.';
COMMENT ON COLUMN rating_claim.page IS 'Evidence: the page of the document with the quote, where 1 is the first page of the file. Null when there is no quote.';
COMMENT ON COLUMN rating_claim.quote IS 'Evidence: the words of the page, copied exactly, at most 300 characters. Null when the evidence is a row of a table, or a state that says that the document has no such statement.';
COMMENT ON COLUMN rating_claim.source_file IS 'Evidence: the name of the published table that holds the row, for example a CSV file inside its ZIP. Null when the evidence is a quote.';
COMMENT ON COLUMN rating_claim.row_key IS 'Evidence: the values that find the row in source_file. Null together with source_file.';
COMMENT ON COLUMN rating_claim.reader IS 'The program or model that read the row.';
COMMENT ON COLUMN rating_claim.reader_version IS 'The version of the reader. Rows of two versions are not directly comparable.';

CREATE TABLE IF NOT EXISTS audit_opinion (
    audit_opinion_key TEXT NOT NULL,
    company_cnpj TEXT NOT NULL,
    reference_date DATE NOT NULL,
    auditor_key TEXT,
    opinion TEXT NOT NULL,
    opinion_as_printed TEXT,
    occurrence INTEGER NOT NULL,
    source TEXT,
    source_id TEXT,
    version INTEGER,
    page INTEGER,
    quote TEXT,
    source_file TEXT,
    row_key TEXT,
    reader TEXT NOT NULL,
    reader_version TEXT NOT NULL,
    CONSTRAINT uq_audit_opinion UNIQUE (audit_opinion_key),
    CONSTRAINT fk_audit_opinion_company FOREIGN KEY (company_cnpj) REFERENCES company (cnpj),
    CONSTRAINT fk_audit_opinion_auditor FOREIGN KEY (auditor_key) REFERENCES provider (provider_key),
    CONSTRAINT ck_audit_opinion_opinion
        CHECK (opinion IN ('unqualified', 'qualified', 'adverse', 'disclaimer', 'not_stated')),
    CONSTRAINT ck_audit_opinion_printed CHECK (opinion = 'not_stated' OR opinion_as_printed IS NOT NULL),
    CONSTRAINT ck_audit_opinion_occurrence CHECK (occurrence >= 1),
    CONSTRAINT fk_audit_opinion_document FOREIGN KEY (source, source_id, version)
        REFERENCES document (source, source_id, version),
    CONSTRAINT fk_audit_opinion_page FOREIGN KEY (source, source_id, version, page)
        REFERENCES page (source, source_id, version, page),
    CONSTRAINT ck_audit_opinion_document
        CHECK ((source IS NULL) = (source_id IS NULL) AND (source IS NULL) = (version IS NULL)),
    CONSTRAINT ck_audit_opinion_quote CHECK (length(quote) <= 300),
    CONSTRAINT ck_audit_opinion_evidence CHECK (
        (source IS NOT NULL AND page IS NOT NULL AND quote IS NOT NULL AND source_file IS NULL AND row_key IS NULL)
        OR (page IS NULL AND quote IS NULL AND source_file IS NOT NULL AND row_key IS NOT NULL))
);
COMMENT ON TABLE audit_opinion IS 'The type of opinion that an independent auditor gave on the statements of a company. The text of the opinion is not stored.';
COMMENT ON COLUMN audit_opinion.audit_opinion_key IS 'The natural key as a hash of its parts: the document or table row, company_cnpj, reference_date, occurrence.';
COMMENT ON COLUMN audit_opinion.company_cnpj IS 'The company whose statements were audited.';
COMMENT ON COLUMN audit_opinion.reference_date IS 'The last day of the period of the statements.';
COMMENT ON COLUMN audit_opinion.auditor_key IS 'The auditor. Null when the source does not name it.';
COMMENT ON COLUMN audit_opinion.opinion IS 'unqualified (sem ressalva), qualified (com ressalva), adverse (adverso), disclaimer (negativa de opinião) or not_stated.';
COMMENT ON COLUMN audit_opinion.opinion_as_printed IS 'The type of opinion exactly as the source gives it. Null only when opinion is not_stated.';
COMMENT ON COLUMN audit_opinion.occurrence IS '1 for almost every row. 2 or more when the same source really prints another row with the same key.';
COMMENT ON COLUMN audit_opinion.source IS 'Evidence: the register that names the document. Null when the evidence is a row of a table that names no document.';
COMMENT ON COLUMN audit_opinion.source_id IS 'Evidence: the identifier of the document in that register. Null together with source.';
COMMENT ON COLUMN audit_opinion.version IS 'Evidence: the version of the document. Null together with source.';
COMMENT ON COLUMN audit_opinion.page IS 'Evidence: the page of the document with the quote, where 1 is the first page of the file. Null when there is no quote.';
COMMENT ON COLUMN audit_opinion.quote IS 'Evidence: the words of the page, copied exactly, at most 300 characters. Null when the evidence is a row of a table.';
COMMENT ON COLUMN audit_opinion.source_file IS 'Evidence: the name of the published table that holds the row, for example a CSV file inside its ZIP. Null when the evidence is a quote.';
COMMENT ON COLUMN audit_opinion.row_key IS 'Evidence: the values that find the row in source_file. Null together with source_file.';
COMMENT ON COLUMN audit_opinion.reader IS 'The program or model that read the row.';
COMMENT ON COLUMN audit_opinion.reader_version IS 'The version of the reader. Rows of two versions are not directly comparable.';

CREATE TABLE IF NOT EXISTS debt_line (
    debt_line_id TEXT NOT NULL,
    company_cnpj TEXT NOT NULL,
    source TEXT NOT NULL,
    source_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    page INTEGER NOT NULL,
    run_id TEXT NOT NULL,
    reader TEXT NOT NULL,
    reader_version TEXT NOT NULL,
    occurrence INTEGER NOT NULL CHECK (occurrence >= 1),
    indexer TEXT NOT NULL
        CHECK (indexer IN ('CDI', 'SELIC', 'IPCA', 'TJLP_TLP', 'USD', 'EUR', 'OTHER_FX', 'FIXED', 'OTHER')),
    currency TEXT CHECK (currency ~ '^[A-Z]{3}$'),
    amount_brl NUMERIC(20, 2) CHECK (amount_brl >= 0),
    amount_as_written NUMERIC(20, 6) CHECK (amount_as_written >= 0),
    unit_factor INTEGER CHECK (unit_factor IN (1, 1000, 1000000, 1000000000)),
    unit_basis TEXT CHECK (unit_basis IN ('stated', 'inferred')),
    swapped_to_cdi BOOLEAN NOT NULL,
    lender TEXT,
    instrument TEXT,
    stated_rate TEXT,
    quote TEXT NOT NULL,
    CONSTRAINT uq_debt_line UNIQUE (debt_line_id),
    CONSTRAINT fk_debt_line_company FOREIGN KEY (company_cnpj) REFERENCES company (cnpj),
    CONSTRAINT fk_debt_line_page FOREIGN KEY (source, source_id, version, page)
        REFERENCES page (source, source_id, version, page),
    CHECK (amount_brl = amount_as_written * unit_factor),
    CHECK ((amount_brl IS NULL) = (amount_as_written IS NULL)
       AND (amount_brl IS NULL) = (unit_factor IS NULL)
       AND (amount_brl IS NULL) = (unit_basis IS NULL))
);
COMMENT ON TABLE debt_line IS 'One loan, financing or debenture line that a company reports in the notes to its financial statements, with its balance and its indexer. To total the debt of a company, add amount_brl for one document and one run only. Every row is a consolidated amount at document.reference_date, never one of the parent-company column or of the prior-year table that the notes print beside it; the loader cannot detect a row that breaks this rule.';
COMMENT ON COLUMN debt_line.debt_line_id IS 'The identifier of the line, computed from its content and its source. The same fact always gets the same identifier.';
COMMENT ON COLUMN debt_line.company_cnpj IS 'The CNPJ of the company that owes the debt.';
COMMENT ON COLUMN debt_line.source IS 'Evidence: the register that names the document.';
COMMENT ON COLUMN debt_line.source_id IS 'Evidence: the identifier of the document in that register.';
COMMENT ON COLUMN debt_line.version IS 'Evidence: the version of the document.';
COMMENT ON COLUMN debt_line.page IS 'The page of the document where the quote was read, where 1 is the first page of the file.';
COMMENT ON COLUMN debt_line.run_id IS 'The extraction run that read the line.';
COMMENT ON COLUMN debt_line.reader IS 'The language model of the run and how it read the pages: text or vision.';
COMMENT ON COLUMN debt_line.reader_version IS 'The version label of the instructions that the model received.';
COMMENT ON COLUMN debt_line.occurrence IS '1 for almost every line. 2 or more when the same page really prints the same line again, so that two equal lines both count.';
COMMENT ON COLUMN debt_line.indexer IS 'What moves the cost or the balance of the debt: CDI, SELIC, IPCA, TJLP_TLP, FIXED or OTHER for debt in reais; USD, EUR or OTHER_FX for debt in a foreign currency, whatever its rate. It is the indexer that the document prints in the line, also when a note says that the printed rates already include swaps. The line is FX debt when the indexer is USD, EUR or OTHER_FX and swapped_to_cdi is false.';
COMMENT ON COLUMN debt_line.currency IS 'The currency in which the debt is owed, as an ISO 4217 code such as BRL, USD, EUR or JPY; amounts are in reais in every case. Null only when the indexer is OTHER_FX and the document does not name the currency.';
COMMENT ON COLUMN debt_line.amount_brl IS 'The balance of the line in reais (R$ 1, not thousands), equal to amount_as_written times unit_factor. 0 is a reported balance of zero; null means that the document gives no amount for the line.';
COMMENT ON COLUMN debt_line.amount_as_written IS 'The number that the document prints for the balance, before the unit factor. Null when the document gives no amount.';
COMMENT ON COLUMN debt_line.unit_factor IS 'How many reais one unit of amount_as_written is worth: 1, 1000, 1000000 or 1000000000. Null when there is no amount.';
COMMENT ON COLUMN debt_line.unit_basis IS 'Where unit_factor comes from: stated (the document gives the unit) or inferred (deduced, for example from the filed total debt). Null when there is no amount.';
COMMENT ON COLUMN debt_line.swapped_to_cdi IS 'True when the document says that a swap turns the cost of the line into CDI. False when the document does not say so, which does not prove that there is no swap.';
COMMENT ON COLUMN debt_line.lender IS 'The bank or creditor, as the document names it. Null when the document names none.';
COMMENT ON COLUMN debt_line.instrument IS 'The type of debt, in the words of the document, for example debentures or bank loan. Null when the document does not say.';
COMMENT ON COLUMN debt_line.stated_rate IS 'The interest rate exactly as the document writes it, for example CDI + 1,50% a.a. Null when the document gives no rate for the line.';
COMMENT ON COLUMN debt_line.quote IS 'The table line or sentence copied from the page exactly as written, in Portuguese. It is the evidence of the fact.';

CREATE TABLE IF NOT EXISTS maturity_bucket (
    maturity_bucket_id TEXT NOT NULL,
    company_cnpj TEXT NOT NULL,
    source TEXT NOT NULL,
    source_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    page INTEGER NOT NULL,
    run_id TEXT NOT NULL,
    reader TEXT NOT NULL,
    reader_version TEXT NOT NULL,
    occurrence INTEGER NOT NULL CHECK (occurrence >= 1),
    period_label TEXT NOT NULL,
    period_basis TEXT NOT NULL CHECK (period_basis IN ('calendar', 'relative')),
    from_months INTEGER CHECK (from_months >= 0),
    to_months INTEGER,
    first_year INTEGER NOT NULL CHECK (first_year BETWEEN 1990 AND 2200),
    last_year INTEGER CHECK (last_year BETWEEN 1990 AND 2200),
    amount_basis TEXT NOT NULL CHECK (amount_basis IN ('carrying', 'undiscounted', 'not_stated')),
    includes_leases BOOLEAN NOT NULL,
    amount_brl NUMERIC(20, 2) NOT NULL CHECK (amount_brl >= 0),
    amount_as_written NUMERIC(20, 6) NOT NULL CHECK (amount_as_written >= 0),
    unit_factor INTEGER NOT NULL CHECK (unit_factor IN (1, 1000, 1000000, 1000000000)),
    unit_basis TEXT NOT NULL CHECK (unit_basis IN ('stated', 'inferred')),
    quote TEXT NOT NULL,
    CONSTRAINT uq_maturity_bucket UNIQUE (maturity_bucket_id),
    CONSTRAINT fk_maturity_bucket_company FOREIGN KEY (company_cnpj) REFERENCES company (cnpj),
    CONSTRAINT fk_maturity_bucket_page FOREIGN KEY (source, source_id, version, page)
        REFERENCES page (source, source_id, version, page),
    CHECK (last_year >= first_year),
    CHECK ((period_basis = 'relative') = (from_months IS NOT NULL)),
    CHECK (period_basis = 'relative' OR to_months IS NULL),
    CHECK (to_months > from_months),
    CHECK (amount_brl = amount_as_written * unit_factor)
);
COMMENT ON TABLE maturity_bucket IS 'The part of the debt of a company that falls due in one year or range of years, from the maturity schedule in the notes. It splits by due date the same debt that debt_line splits by indexer, so never add the two tables together. A document can print two schedules of the same debt, so add buckets of one document, one run, one period_basis and one amount_basis only. Every row is a consolidated amount at document.reference_date, never one of the parent-company column or of the prior-year table that the notes print beside it; the loader cannot detect a row that breaks this rule.';
COMMENT ON COLUMN maturity_bucket.maturity_bucket_id IS 'The identifier of the bucket, computed from its content and its source. The same fact always gets the same identifier.';
COMMENT ON COLUMN maturity_bucket.company_cnpj IS 'The CNPJ of the company that owes the debt.';
COMMENT ON COLUMN maturity_bucket.source IS 'Evidence: the register that names the document.';
COMMENT ON COLUMN maturity_bucket.source_id IS 'Evidence: the identifier of the document in that register.';
COMMENT ON COLUMN maturity_bucket.version IS 'Evidence: the version of the document.';
COMMENT ON COLUMN maturity_bucket.page IS 'The page of the document where the quote was read, where 1 is the first page of the file.';
COMMENT ON COLUMN maturity_bucket.run_id IS 'The extraction run that read the bucket. Add buckets of one document, one run, one period_basis and one amount_basis only.';
COMMENT ON COLUMN maturity_bucket.reader IS 'The language model of the run and how it read the pages: text or vision.';
COMMENT ON COLUMN maturity_bucket.reader_version IS 'The version label of the instructions that the model received.';
COMMENT ON COLUMN maturity_bucket.occurrence IS '1 for almost every bucket. 2 or more when the same page really prints the same line again, so that two equal lines both count.';
COMMENT ON COLUMN maturity_bucket.period_label IS 'The period exactly as the document writes it, for example 2026, 2031 em diante or de 1 a 2 anos. The label Circulante (current) shows no year: it is the part due within 12 months of document.reference_date, so read its years from first_year and last_year.';
COMMENT ON COLUMN maturity_bucket.period_basis IS 'How the document writes the period: calendar (it prints years, such as 2026) or relative (it prints a distance from document.reference_date, such as de 1 a 2 anos). first_year and last_year are filled in both cases. One exception: a row labelled Circulante prints no year, but it is calendar when the other rows of its schedule are years and document.reference_date is 31 December; its year is then the year after reference_date. In every other case it is relative, months 0 to 12.';
COMMENT ON COLUMN maturity_bucket.from_months IS 'The period starts on the day after document.reference_date plus this number of months: 0 for até 1 ano, 12 for de 1 a 2 anos and for 13 a 24 meses. Null when period_basis is calendar.';
COMMENT ON COLUMN maturity_bucket.to_months IS 'The period ends on document.reference_date plus this number of months, that day included: 12 for até 1 ano, 24 for de 1 a 2 anos. Null when period_basis is calendar, and also when a relative period has no end, as in acima de 5 anos.';
COMMENT ON COLUMN maturity_bucket.first_year IS 'The first calendar year in which this part of the debt falls due, for example 2031 for 2031 em diante. For a relative period it is the year of the first day, computed from document.reference_date and from_months. When reference_date is not 31 December, a relative period of 12 months touches two calendar years, so neighbouring buckets of one company overlap in calendar years: select them by from_months and to_months, not by year. A year that the document prints is stored as printed, and such a company can mean its fiscal year.';
COMMENT ON COLUMN maturity_bucket.last_year IS 'The last calendar year of the period, equal to first_year for a single year. For a relative period it is the year of the last day, computed from document.reference_date and to_months. Null when the period has no end, as in 2031 em diante or acima de 5 anos.';
COMMENT ON COLUMN maturity_bucket.amount_basis IS 'What the amount measures: carrying (a part of the debt balance in the balance sheet, usually from the loans or debentures note), undiscounted (contractual cash flows that include future interest, usually from the liquidity risk note, so they add up to more than the balance) or not_stated (the note does not make it clear). Never add amounts of different bases together.';
COMMENT ON COLUMN maturity_bucket.includes_leases IS 'True when the printed amounts of the schedule contain lease liabilities, because the document prints no total without them. The sum of such buckets is then higher than the balance of loans and debentures, so do not compare it with the sum of debt_line, which holds no lease. False when the document does not say that leases are inside.';
COMMENT ON COLUMN maturity_bucket.amount_brl IS 'The amount that falls due in the period, in reais (R$ 1, not thousands), equal to amount_as_written times unit_factor. 0 means that nothing falls due in the period.';
COMMENT ON COLUMN maturity_bucket.amount_as_written IS 'The number that the document prints for the amount, before the unit factor.';
COMMENT ON COLUMN maturity_bucket.unit_factor IS 'How many reais one unit of amount_as_written is worth: 1, 1000, 1000000 or 1000000000.';
COMMENT ON COLUMN maturity_bucket.unit_basis IS 'Where unit_factor comes from: stated (the document gives the unit) or inferred (deduced, for example from the filed total debt).';
COMMENT ON COLUMN maturity_bucket.quote IS 'The table line or sentence copied from the page exactly as written, in Portuguese. It is the evidence of the fact.';

CREATE TABLE IF NOT EXISTS covenant (
    covenant_id TEXT NOT NULL,
    company_cnpj TEXT NOT NULL,
    source TEXT NOT NULL,
    source_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    page INTEGER NOT NULL,
    run_id TEXT NOT NULL,
    reader TEXT NOT NULL,
    reader_version TEXT NOT NULL,
    occurrence INTEGER NOT NULL CHECK (occurrence >= 1),
    metric TEXT NOT NULL
        CHECK (metric IN ('net_debt_to_ebitda', 'ebitda_to_interest', 'current_ratio', 'debt_to_equity', 'equity',
                          'cash', 'other')),
    metric_as_written TEXT NOT NULL,
    comparator TEXT NOT NULL CHECK (comparator IN ('<=', '<', '>=', '>', 'not_stated')),
    threshold NUMERIC(18, 6) NOT NULL,
    current_level NUMERIC(18, 6),
    level_unit TEXT NOT NULL CHECK (level_unit IN ('times', 'percent', 'reais')),
    threshold_as_written NUMERIC(18, 6) CHECK (threshold_as_written >= 0),
    current_level_as_written NUMERIC(18, 6),
    unit_factor INTEGER CHECK (unit_factor IN (1, 1000, 1000000, 1000000000)),
    unit_basis TEXT CHECK (unit_basis IN ('stated', 'inferred')),
    test_frequency TEXT NOT NULL
        CHECK (test_frequency IN ('monthly', 'quarterly', 'semiannual', 'annual', 'other', 'not_stated')),
    instrument TEXT,
    compliance_status TEXT NOT NULL
        CHECK (compliance_status IN ('complied', 'breached', 'waived', 'not_stated')),
    quote TEXT NOT NULL,
    CONSTRAINT uq_covenant UNIQUE (covenant_id),
    CONSTRAINT fk_covenant_company FOREIGN KEY (company_cnpj) REFERENCES company (cnpj),
    CONSTRAINT fk_covenant_page FOREIGN KEY (source, source_id, version, page)
        REFERENCES page (source, source_id, version, page),
    CHECK ((level_unit = 'reais') = (threshold_as_written IS NOT NULL)
       AND (level_unit = 'reais') = (unit_factor IS NOT NULL)
       AND (level_unit = 'reais') = (unit_basis IS NOT NULL)
       AND (level_unit = 'reais' AND current_level IS NOT NULL) = (current_level_as_written IS NOT NULL)),
    CHECK (threshold = threshold_as_written * unit_factor),
    CHECK (current_level = current_level_as_written * unit_factor),
    CHECK (metric = 'other' OR (metric IN ('equity', 'cash')) = (level_unit = 'reais'))
);
COMMENT ON TABLE covenant IS 'A financial ratio or amount that a company promised its creditors to keep above or below a limit. A breach can let the creditors demand early payment, but it is not in itself a credit event. This table does not hold the unpaid amount that triggers a cross-default or an acceleration of the debt, because it is not a level that the company must keep. It does not hold non-financial obligations either, such as limits on pledges, asset sales or a change of control.';
COMMENT ON COLUMN covenant.covenant_id IS 'The identifier of the covenant, computed from its content and its source. The same fact always gets the same identifier.';
COMMENT ON COLUMN covenant.company_cnpj IS 'The CNPJ of the company that must respect the covenant.';
COMMENT ON COLUMN covenant.source IS 'Evidence: the register that names the document.';
COMMENT ON COLUMN covenant.source_id IS 'Evidence: the identifier of the document in that register.';
COMMENT ON COLUMN covenant.version IS 'Evidence: the version of the document.';
COMMENT ON COLUMN covenant.page IS 'The page of the document where the quote was read, where 1 is the first page of the file.';
COMMENT ON COLUMN covenant.run_id IS 'The extraction run that read the covenant.';
COMMENT ON COLUMN covenant.reader IS 'The language model of the run and how it read the pages: text or vision.';
COMMENT ON COLUMN covenant.reader_version IS 'The version label of the instructions that the model received.';
COMMENT ON COLUMN covenant.occurrence IS '1 for almost every covenant. 2 or more when the same page really prints the same line again, so that two equal lines both count.';
COMMENT ON COLUMN covenant.metric IS 'What is tested: a ratio (net_debt_to_ebitda, ebitda_to_interest, current_ratio, debt_to_equity), an amount in reais (equity, which is patrimônio líquido, or cash, which is caixa e equivalentes), or other for any different ratio or amount, which metric_as_written then names. A minimum equity is equity with the comparator >=.';
COMMENT ON COLUMN covenant.metric_as_written IS 'The name of the ratio or amount exactly as the document writes it, for example Dívida Líquida/EBITDA Ajustado. Definitions differ between contracts.';
COMMENT ON COLUMN covenant.comparator IS 'How the ratio or amount must stand against the threshold for the company to comply: <=, <, >=, > or not_stated. For example <= with a threshold of 3.5 means at most 3.5. not_stated means that the document prints a limit and no word that says which side complies: never assume a direction, and leave such a row out of any test of current_level against threshold.';
COMMENT ON COLUMN covenant.threshold IS 'The limit of the ratio or amount, in the unit that level_unit gives. A limit in reais is in R$ 1, not thousands, equal to threshold_as_written times unit_factor.';
COMMENT ON COLUMN covenant.current_level IS 'The level of the ratio or amount that the company reports in the document, in the unit that level_unit gives; it can be negative, for example with net cash. Null when the document does not state it, or states it in another unit than the limit.';
COMMENT ON COLUMN covenant.level_unit IS 'The unit of threshold and current_level: times (3.5 means 3.5 to 1), percent (60 means 60 %) or reais (50000000 means R$ 50 million). Never compare or average levels of different units.';
COMMENT ON COLUMN covenant.threshold_as_written IS 'The number that the document prints for a limit in reais, before the unit factor, for example 50 in R$ 50 milhões. Null when level_unit is times or percent.';
COMMENT ON COLUMN covenant.current_level_as_written IS 'The number that the document prints for the current level in reais, before the same unit factor as the limit. Null when level_unit is times or percent, or when current_level is null.';
COMMENT ON COLUMN covenant.unit_factor IS 'How many reais one unit of threshold_as_written and current_level_as_written is worth: 1, 1000, 1000000 or 1000000000. Null when level_unit is times or percent.';
COMMENT ON COLUMN covenant.unit_basis IS 'Where unit_factor comes from: stated (the document gives the unit) or inferred (deduced from other figures). Null when level_unit is times or percent.';
COMMENT ON COLUMN covenant.test_frequency IS 'How often the ratio or amount is tested: monthly, quarterly, semiannual, annual, other, or not_stated when the document does not say.';
COMMENT ON COLUMN covenant.instrument IS 'The debt that carries the covenant, in the words of the document, for example 5ª emissão de debêntures. Null when the document does not tie the covenant to a named debt.';
COMMENT ON COLUMN covenant.compliance_status IS 'What the document says about compliance: complied, breached, waived (the creditors accepted a breach) or not_stated. It is never deduced from current_level.';
COMMENT ON COLUMN covenant.quote IS 'The table line or sentence copied from the page exactly as written, in Portuguese. It is the evidence of the fact.';
