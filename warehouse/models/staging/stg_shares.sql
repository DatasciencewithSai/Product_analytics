select share_id, inviter_user_id, platform, created_at as sent_at, accepted_at, invitee_user_id
from {{ source('raw', 'list_shares') }}
