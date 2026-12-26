DROP TABLE IF EXISTS listing, link, alias, entity CASCADE;

CREATE TABLE entity (
    id        text PRIMARY KEY,
    name      text NOT NULL,
    kind      text NOT NULL CHECK (kind IN ('company', 'person', 'unknown')),
    countries text,
    frozen    boolean NOT NULL,           -- on an EU asset-freeze list
    -- second lock behind pipeline/extract.py: nobody unlisted can have a name
    CHECK (kind = 'company' OR frozen OR name IN ('Private person', 'Name withheld'))
);
CREATE TABLE alias (
    entity text NOT NULL REFERENCES entity,
    name   text NOT NULL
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
CREATE TABLE listing (
    entity     text NOT NULL REFERENCES entity,
    kind       text NOT NULL CHECK (kind IN ('freeze', 'other', 'unconfirmed')),
    source     text NOT NULL,
    measure    text,
    regulation text,
    act        text,
    since      text,
    url        text
);
