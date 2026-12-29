-- On phones, where nothing blocks events, clean client counts must be within 2% of the backend.
select platform, sum(clean_events) as clean_events, sum(backend_invites) as backend_invites
from {{ ref('rpt_telemetry_health') }}
where platform <> 'web'
group by platform
having abs(sum(clean_events) / sum(backend_invites) - 1) > 0.02
