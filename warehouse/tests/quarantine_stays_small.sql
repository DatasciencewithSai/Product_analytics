{{ config(severity='warn') }}
-- Warn when over 1% of a normal day's events break the tracking plan.
select * from {{ source('raw', 'load_log') }} where rows_read >= 1000 and rows_quarantined > 0.01 * rows_read
