-- Track status summaries per race lap where non-green conditions occur.
-- FastF1 TrackStatus codes: 1=Green, 2=Yellow, 4=Safety Car, 5=Red Flag, 6=VSC, 7=VSC Ending.
select
    season,
    round,
    lap_number,
    max(event_name) as event_name,
    max(track_status) as track_status,
    bool_or(coalesce(track_status, '1') like '%4%') as has_safety_car,
    bool_or(
        coalesce(track_status, '1') like '%6%'
        or coalesce(track_status, '1') like '%7%'
    ) as has_vsc,
    bool_or(coalesce(track_status, '1') like '%5%') as has_red_flag,
    bool_or(coalesce(track_status, '1') like '%2%') as has_yellow_flag
from {{ ref('stg_laps') }}
where coalesce(track_status, '1') <> '1'
group by season, round, lap_number
