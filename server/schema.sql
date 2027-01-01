CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
DROP TABLE IF EXISTS company, question, passage, document, listing, link, alias, entity CASCADE;

CREATE TABLE entity (
    id        text PRIMARY KEY,
    name      text NOT NULL,
    label     text NOT NULL,              -- short name in Latin letters
    kind      text NOT NULL CHECK (kind IN ('company', 'person', 'unknown')),
    countries text,
    frozen    boolean NOT NULL,           -- on an EU asset-freeze list
    -- second lock behind pipeline/extract.py: nobody unlisted can have a name
    CHECK (kind = 'company' OR frozen OR (name IN ('Private person', 'Name withheld') AND label = name))
);
CREATE TABLE alias (
    entity text NOT NULL REFERENCES entity,
    name   text NOT NULL,
    key    text NOT NULL                  -- how it sounds, without legal form (server/names.py)
);
CREATE TABLE link (
    owner   text NOT NULL REFERENCES entity,
    asset   text NOT NULL REFERENCES entity,
    share   numeric CHECK (share > 0 AND share <= 100),  -- empty when the source gives none
    exact   boolean NOT NULL,             -- false: only the lower end of a range is known
    since   text,
    sources text NOT NULL,
    PRIMARY KEY (owner, asset)
);
CREATE TABLE company (  -- what a company does, without the names of people
    entity     text PRIMARY KEY REFERENCES entity,
    registered text,                      -- earliest date in the registers
    closed     text,
    facts      jsonb NOT NULL             -- from Wikidata and Wikipedia: about, industry, revenue [amount, currency, year] ...
);
CREATE TABLE listing (
    entity     text NOT NULL REFERENCES entity,
    kind       text NOT NULL CHECK (kind IN ('freeze', 'suspended', 'other', 'unconfirmed')),
    source     text NOT NULL,
    measure    text,
    regulation text,
    act        text,
    since      text,
    url        text,
    entry      text,                      -- number in the regulation's annex
    reason     text                       -- the EU's own words
);
CREATE TABLE document (
    id        text PRIMARY KEY,
    title     text NOT NULL,
    short     text NOT NULL,
    kind      text NOT NULL CHECK (kind IN ('law', 'guidance', 'ruling', 'listing', 'note')),
    publisher text NOT NULL,
    date      text NOT NULL,
    version   text,
    url       text,
    about     text[] NOT NULL DEFAULT '{}'  -- companies a note or listing belongs to
);
CREATE TABLE passage (
    id        int PRIMARY KEY,
    document  text NOT NULL REFERENCES document,
    place     text NOT NULL,              -- "Article 2", "Paragraph 63"
    body      text NOT NULL,
    embedding vector(1024) NOT NULL,
    words     tsvector GENERATED ALWAYS AS (
        to_tsvector('english', place || ' ' || body) || to_tsvector('german', place || ' ' || body)) STORED
);
CREATE TABLE question (  -- everyday questions a legal passage answers, written by the AI and used only to find it
    passage   int NOT NULL REFERENCES passage,
    text      text NOT NULL,
    embedding vector(1024) NOT NULL
);

CREATE TABLE IF NOT EXISTS spending (who text, day date, usd double precision NOT NULL, PRIMARY KEY (who, day));
CREATE TABLE IF NOT EXISTS daily_salt (day date PRIMARY KEY, salt text NOT NULL);
