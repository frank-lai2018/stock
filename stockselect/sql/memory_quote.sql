-- 既有 twstock 增量安裝。時間皆採台北時間，保留來源只提供日期的精度。
CREATE TABLE IF NOT EXISTS public.memory_quote (
    series varchar(32) NOT NULL,
    kind varchar(10) NOT NULL CHECK (kind IN ('spot', 'contract', 'outlook')),
    quoted_on date NOT NULL,
    published_at timestamp NOT NULL,
    date_only boolean NOT NULL,
    usd numeric(18,6),
    source varchar(120) NOT NULL,
    url varchar(500) NOT NULL DEFAULT '',
    note varchar(500) NOT NULL DEFAULT '',
    recorded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (series, kind, quoted_on, published_at),
    CHECK (published_at::date >= quoted_on),
    CHECK ((kind = 'outlook' AND usd IS NULL AND note <> '') OR
           (kind <> 'outlook' AND usd IS NOT NULL AND usd > 0 AND usd < 'Infinity'::numeric))
);
