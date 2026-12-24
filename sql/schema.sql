-- archive: the real Upworthy tests, rebuilt from the download.   app: accounts and the tests people create here.
CREATE SCHEMA IF NOT EXISTS archive;
CREATE SCHEMA IF NOT EXISTS app;

CREATE TABLE IF NOT EXISTS archive.tests (
    test_id        text PRIMARY KEY,
    part           text NOT NULL CHECK (part IN ('exploratory', 'holdout', 'confirmatory')),
    created_on     date NOT NULL,
    title          text NOT NULL,                      -- the first headline
    changed        text NOT NULL CHECK (changed IN ('headline', 'image', 'both', 'other text')),
    versions       integer NOT NULL,
    visitors       bigint NOT NULL,
    clicks         bigint NOT NULL,
    faulty_period  boolean NOT NULL,                   -- the authors advise against tests from 25 June 2013 to 10 January 2014
    split_p        double precision,                   -- was every version shown equally often?
    p_value        double precision,                   -- do the versions differ in clicks?
    q_value        double precision,                   -- the same, allowing for thousands of tests; valid tests only
    lift           double precision,                   -- best version against the average of the test
    result         text NOT NULL CHECK (result IN ('clear difference', 'no clear difference', 'broken split', 'one version'))
);
CREATE TABLE IF NOT EXISTS archive.versions (
    test_id text NOT NULL REFERENCES archive.tests ON DELETE CASCADE,
    number integer NOT NULL, headline text, summary text, image_id text,
    visitors integer NOT NULL CHECK (visitors > 0), clicks integer NOT NULL CHECK (clicks BETWEEN 0 AND visitors),
    chosen boolean NOT NULL,                           -- picked by Upworthy's editors afterwards
    PRIMARY KEY (test_id, number)
);
CREATE INDEX IF NOT EXISTS tests_by_date ON archive.tests (created_on);
CREATE INDEX IF NOT EXISTS headline_words ON archive.versions USING gin (to_tsvector('english', coalesce(headline, '')));
CREATE TABLE IF NOT EXISTS archive.findings (name text PRIMARY KEY, value jsonb NOT NULL);

CREATE TABLE IF NOT EXISTS app.users (
    user_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL, password_hash text NOT NULL, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS one_name ON app.users (lower(name));
CREATE TABLE IF NOT EXISTS app.sessions (              -- only a fingerprint of the cookie is kept, so a stolen table opens no account
    token_hash bytea PRIMARY KEY, user_id integer NOT NULL REFERENCES app.users ON DELETE CASCADE, expires_at timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS app.failed_logins (name text NOT NULL, at timestamptz NOT NULL DEFAULT now());

CREATE TABLE IF NOT EXISTS app.experiments (
    experiment_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    owner_id integer REFERENCES app.users ON DELETE CASCADE,       -- empty for the built-in examples
    name text NOT NULL, change text NOT NULL CHECK (change IN ('button', 'delivery', 'reviews', 'price')), metric text NOT NULL CHECK (metric IN ('basket', 'purchase')),
    baseline double precision NOT NULL CHECK (baseline > 0 AND baseline < 1),
    min_effect double precision NOT NULL CHECK (min_effect > 0 AND baseline + min_effect < 1),
    planned integer NOT NULL CHECK (planned > 0),                  -- visitors per version
    status text NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'finished')),
    verdict text CHECK (verdict IN ('launch', 'keep', 'no difference', 'broken split', 'stopped')),
    truth jsonb,                                                   -- what the simulator was told, revealed when the test ends
    created_at timestamptz NOT NULL DEFAULT now(), finished_at timestamptz,
    CHECK ((status = 'finished') = (verdict IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS app.visitors (
    experiment_id integer NOT NULL REFERENCES app.experiments ON DELETE CASCADE,
    visitor_id text NOT NULL, version char(1) NOT NULL CHECK (version IN ('A', 'B')),
    arrival bigint GENERATED ALWAYS AS IDENTITY,                   -- order of arrival
    seen_at timestamptz NOT NULL DEFAULT now(), basket boolean NOT NULL DEFAULT false, purchase boolean NOT NULL DEFAULT false,
    PRIMARY KEY (experiment_id, visitor_id)                        -- one person counts once, however often they return
);
CREATE INDEX IF NOT EXISTS visitors_in_order ON app.visitors (experiment_id, arrival);
