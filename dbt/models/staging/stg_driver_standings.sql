select
    season,
    after_round,
    position,
    points,
    wins,
    driver_id,
    driver_code,
    driver_name,
    constructor_name
from {{ source('raw', 'jolpica_driver_standings') }}
