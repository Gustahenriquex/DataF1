select
    season,
    round,
    driver,
    team,
    stint,
    case
        when compound is null or upper(trim(compound)) in ('', 'NONE', 'NAN', 'NULL', 'NA')
            then 'UNKNOWN'
        when upper(trim(compound)) in ('SOFT', 'MEDIUM', 'HARD', 'INTERMEDIATE', 'WET', 'UNKNOWN')
            then upper(trim(compound))
        else 'UNKNOWN'
    end as compound,
    start_lap,
    end_lap,
    laps,
    tyre_life_start,
    fresh_tyre,
    clean_laps
from {{ source('raw', 'fastf1_stints') }}
