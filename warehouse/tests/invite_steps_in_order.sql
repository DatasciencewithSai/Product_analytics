-- An invite can't be opened before it was sent, or accepted before it was opened.
-- One minute of slack for time spent on the network.
select * from {{ ref('fct_shares') }}
where opened_at < sent_at - interval 1 minute or accept_tracked_at < opened_at - interval 1 minute
