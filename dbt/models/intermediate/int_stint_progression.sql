with race_lengths as (
    select
        season,
        round,
        max(lap_number) as race_total_laps
    from {{ ref('stg_laps') }}
    group by season, round
)
select
    l.season,
    l.round,
    l.event_name,
    l.driver,
    l.team,
    l.lap_number,
    l.lap_time_s,
    l.sector1_s,
    l.sector2_s,
    l.sector3_s,
    l.stint,
    l.compound,
    l.tyre_life,
    l.fresh_tyre,
    l.position,
    l.track_status,
    l.is_clean,
    s.start_lap as stint_start_lap,
    s.end_lap as stint_end_lap,
    (l.lap_number - s.start_lap + 1) as lap_in_stint,
    rl.race_total_laps,
    case
        when rl.race_total_laps > 0
        then (rl.race_total_laps - l.lap_number)::double precision / rl.race_total_laps
        else null
    end as fuel_fraction_remaining
from {{ ref('stg_laps') }} l
left join {{ ref('stg_stints') }} s
    on s.season = l.season
   and s.round = l.round
   and s.driver = l.driver
   and s.stint = l.stint
left join race_lengths rl
    on rl.season = l.season
   and rl.round = l.round
where l.is_clean
  and l.lap_time_s is not null
