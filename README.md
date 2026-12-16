# HOLY BOOSTS Discord support bot

Python 3.11+ ticket bot for Discord, deployable from GitHub to Railway. Discord, SellAuth and storage secrets/config belong in environment variables, never source control.

## Features

- Persistent department selector, ticket actions, stable sequential ticket numbers, duplicate-ticket protection, and SQLite WAL persistence.
- Slash-command guide: `/help` shows a private, permission-filtered list. Registered commands are `/help`, `/ticketpanel`, `/mark`, `/stats`, `/staff-leaderboard`, `/reset-claims`, `/add-staff`, `/remove-staff`, `/set-staff-category`, `/add-owner`, `/remove-owner`, `/ticket-info`, `/ticket-reopen`, `/ticket-transfer`, `/ticket-claim`, `/ticket-close`, `/ticket-setup`, `/ticket-logs`, `/ticket-queue`, and `/staff-available`. The requested `/ticket-setup`, `/ticket-info`, `/ticket-reopen`, `/ticket-transfer`, `/ticket-claim`, `/ticket-close`, `/mark`, `/add-owner`, and `/remove-owner` commands are present; no requested spec commands are missing.
- Staff stats show total claims, open assignments, resolved and closed counts, recent ticket numbers, and average customer rating. Owners may inspect another staff member. Staff leaderboard pages through claims, resolved and active assigned counts; bots are omitted and departed members are identified by ID.
- Owner claim reset uses a staff picker and explicit Confirm/Cancel. It applies a persistent baseline offset, preserves claim rows/assignments, disallows self-reset and writes an audit event.
- Ticket claim checks availability and a configured destination before modifying channel permissions; a database transaction serializes competing claim attempts. It moves to the category, restricts staff visibility to the claimant, and retains access for the assigned member, customer and bot owners. `/ticket-transfer` records a new assignment. Reopening a ticket reuses the same ticket number; if its channel was deleted, it recreates a private channel with stored opener/owner/staff permissions. Reopening does not add a claim.
- Paid/completed SellAuth verification; rejects 404/missing, unpaid/refunded or Discord-ID mismatch; replacement marker is globally unique. `customer.discord_id` is optional in SellAuth, so a missing ID is not treated as proof of customer ownership.
- On close, HTML transcript is escaped, stored under `TRANSCRIPT_PATH`, referenced from SQLite, and sent by DM alongside a 1–5 star rating prompt. DMs-disabled/unavailable customers cause staff/log-channel notification. Ratings are retained and included in staff stats.
- Audit records are written to SQLite and, when configured and reachable, the log channel for ticket creation, invoice verification, claims, transfers, resolution, replacement marking, closure, transcript generation and resets (plus rating/admin actions).

## SellAuth invoice behavior and limitations

This integration uses `GET https://api.sellauth.com/v1/shops/{shopId}/invoices/{invoiceId}` with Bearer authentication as documented in [Get Invoice](https://sellauth.mintlify.site/api-reference/invoices/get-invoice). It only considers `completed` or `paid` statuses eligible, checks Discord identity only if SellAuth returns an ID, and stores the response for staff inspection. If the response includes `unique_id`, it is stored as the invoice reference.

The documented response example does not define a customer invoice URL; it shows `external_url` and `redirect_url` which can be null, and the docs do not explain either field as a customer invoice deep link or define a dashboard invoice URL format. Therefore View Invoice displays a staff-only embed with verified ID, status, customer email, product and available payment details, and explicitly instructs staff to open it in the SellAuth dashboard. **No URL is constructed or invented.** Sources: [Get Invoice](https://sellauth.mintlify.site/api-reference/invoices/get-invoice), [Managing Invoices](https://sellauth.mintlify.site/guides/invoices).

If SellAuth omits `customer.discord_id`, there is no API-backed ownership assertion; staff should review the invoice/customer evidence before fulfilment. There are no production credentials or live Discord/SellAuth account for live-system tests.

## Configuration

Required environment variables: `DISCORD_TOKEN`, `GUILD_ID` (optional; when set, slash commands sync to this guild), `SELLAUTH_API_KEY`, `SELLAUTH_SHOP_ID`, `DATABASE_PATH`, `TRANSCRIPT_PATH`, `LOG_CHANNEL_ID` (optional but recommended), `OWNER_IDS` (comma-separated Discord user IDs), and `STAFF_ROLE_IDS` (comma-separated Discord role IDs). `add-staff` and `remove-staff` also manage persistent runtime role IDs in SQLite. `assets/banner.png` is optional.

## Deploy to Railway/GitHub (11 steps)

1. In Discord Developer Portal, create an application and bot. Copy its token to Railway as `DISCORD_TOKEN`; never commit it or place it in the repository.
2. Under Bot → Privileged Gateway Intents, enable **Server Members Intent** and **Message Content Intent**. The bot also requests guild intent in code.
3. Generate the invite with `bot` and `applications.commands` scopes. Grant View Channels, Manage Channels, Send Messages, Read Message History, Attach Files, Embed Links, and Manage Roles only if needed. Do not grant Administrator unless you knowingly accept that risk. Place the bot role above roles it must manage.
4. Create a GitHub repository and upload the project root contents (including `requirements.txt`, `Procfile` and `railway.json`); do not upload `.env`, API keys, tokens, local DBs or transcript data.
5. Create a Railway project and deploy a service from the GitHub repository.
6. In Railway service Variables, set `DISCORD_TOKEN`, `GUILD_ID`, `SELLAUTH_API_KEY`, `SELLAUTH_SHOP_ID`, `LOG_CHANNEL_ID`, `OWNER_IDS`, `STAFF_ROLE_IDS`, `DATABASE_PATH=/data/holyboosts.db`, and `TRANSCRIPT_PATH=/data/transcripts`. Use comma-separated IDs for owner/role lists. `GUILD_ID` may be empty for global slash command sync.
7. Attach a persistent Railway Volume to the service mounted at **`/data`**. This is required to retain SQLite data and saved transcripts across deploys/restarts.
8. Deploy/redeploy and inspect Railway logs. Startup needs a writable volume and valid bot token; SellAuth actions additionally need API key and shop ID.
9. In the target Discord server, confirm bot channel access and role hierarchy. Create a private staff destination category and a log channel. Ensure channel overwrites allow the bot to create/edit/delete channels and deliver files.
10. As staff, run `/ticket-setup`; each staff member sets their claim destination using `/set-staff-category`. An owner can add runtime role access via `/add-staff`. Verify availability with `/staff-available`.
11. Run `/ticketpanel` in the desired public support channel. If using a banner, put the image at **`assets/banner.png`** in the repository root’s assets directory (exact lowercase filename), commit and redeploy before publishing. Test an invoice, claim, close, transcript DM and reopen in a non-production test server first.

## Verification

Run `pip install -r requirements.txt`, `python -m compileall -q .`, `python -m pytest -q`. Tests cover database restart and numbering, sequential/concurrent assignment behavior, reset history, replacement uniqueness, mocked invoice eligibility and identity cases, permission role logic, HTML escaping, and emoji fallback.

## Remaining production caveats

- No real Discord/SellAuth credentials were available, so gateway interactions, dashboard API behavior and permissions need staging-server QA.
- DMs can be disabled, unavailable, or delivery may fail; staff are notified where a configured log channel exists and the transcript remains saved locally.
- SellAuth response does not bind customer ownership if its Discord ID is absent; staff review is necessary.
- Custom runtime staff roles are persistent, while environment-provided `STAFF_ROLE_IDS` remain authoritative and cannot be removed by `/remove-staff` (change the environment to remove those).
- Transcript attachments are represented as escaped links to Discord attachment URLs; Discord’s retention/availability for those links is external to this bot.
