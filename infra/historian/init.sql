-- One row per change of one PLC variable.
CREATE TABLE signals (
    time   timestamptz NOT NULL,          -- when it happened, by the wall clock
    sim_ms bigint,                        -- simulated time since Play; differs from the wall clock above 1x speed
    line   text NOT NULL,
    tag    text NOT NULL,                 -- the variable's name in the PLC
    value  double precision NOT NULL      -- true and false are 1 and 0
);
SELECT create_hypertable('signals', 'time');
CREATE INDEX ON signals (line, tag, time DESC);
