# Platform Admin Area

The platform admin area is exclusively accessible to users with the platform role **admin**. It enables platform-wide management of all tenants and users — independent of the tenant-scoped tenant-admin role.

---

## Prerequisites

- Platform role **admin** (distinct from the tenant-admin role)
- Access via the **Platform administration** entry in the side navigation (address `/admin/platform`)

!!! warning "Do not confuse with tenant-admin"
    The platform-admin role is a **platform-wide** special role. It grants access to data across all tenants. The tenant-admin role, by contrast, is limited to a single tenant and is assigned via **Settings > Tenants > Members**.

---

## Opening platform administration {#opening-platform-administration}

As a platform admin you see the **Platform administration** entry in the side navigation, below **Settings**. It opens the page `/admin/platform`, your starting point for everything that concerns the whole installation:

- the **operating mode** cards (Light, Full, Enterprise) with the mode currently active
- the platform's **figures**
- the ways into the admin pages: **Manage OIDC providers**, **Manage plans** and **Open import** ("Import a garden" card)
- the **Organizations** (all tenants) and **Users** tables, where the pencil icon opens a tenant or a user account for editing
- the **Duplicate catalogue entries** card, where you resolve shared entries with the same name (see [Resolving duplicate catalogue entries](#duplicate-catalogue-entries))
- the **Public plant profiles** card, where you block a single profile (see [Public plant profiles](#public-plant-profiles))
- the **Moderate contributed images** card, where you release users' pest photos to everyone

Every admin page leads back here through its back arrow and the breadcrumb navigation. Anyone who is not a platform admin does not see the entry; opening the address directly shows a notice that the permission is missing.

!!! info "Formerly under Settings"
    Platform administration used to be the **Platform Mode** tab of your personal **Settings**, and the **Moderate contributed images** card sat in the **Integrations** tab. Settings no longer hold this content. If you bookmarked the old address, you now land on the first settings group — open platform administration from the side navigation. <!-- Issue #2935 -->

In light mode you, as the only operator, are a platform admin automatically. There the page shows the operating mode cards and the **Duplicate catalogue entries**, **Public plant profiles** and **Moderate contributed images** cards; figures, tenants, users and the other admin pages exist in full mode only.

---

## Distinction: Platform-Admin vs. Tenant-Admin

| Function | Platform Admin | Tenant Admin |
|---------|---------------|-------------|
| Manage all tenants | Yes | No |
| Platform-wide user management | Yes | No |
| View tenant statistics | Yes | No |
| Configure OIDC providers | Yes | No |
| Manage own tenant's members | Yes | Yes |
| Tenant locations and plant data | Yes | Yes |

---

## Tenant Management

In the **Organizations** table of **Platform administration** you can:

- View all platform tenants (name, slug, member count, creation date)
- Deactivate or delete individual tenants
- Manage a tenant's members on their behalf

### Plans and quotas

Every tenant has a **plan**. A plan sets how much a tenant may use: active members, service accounts, storage in MB, photos per plant and the three daily AI budgets (requests per account, requests of the whole tenant, tokens of the tenant). An empty quota means "as the server setting" — the value the operator sets through an environment variable applies.

- Every tenant starts on the plan **Standard**. All its quotas are empty, so it behaves exactly like an installation without plans. You can rename and change it, but not delete it.
- Only you as platform admin create further plans, and only you assign a plan to a tenant. A tenant's management cannot choose its own plan.
- A lower quota removes nothing: a tenant above its new limit keeps its members, files and photos; only the next creation is refused. A plan change applies from the next check.
- The member quota stays capped by `TENANT_MAX_MEMBERS_CEILING`; every other quota may lie above the server setting.
- **Careful with `0`:** for storage and photos per plant `0` means "unlimited", for the AI budgets "budget off" — either way there is no limit then, not "nothing allowed".
- The `platform` tenant always follows the server settings and is assigned no plan, so you can always add further platform admins.
- Assigning and changing need no password confirmation, but they are written to the security audit (`tenant_plan_changed`, `plan_created`, `plan_changed`, `plan_deleted`).
- Every member sees their tenant's plan and usage through `GET /api/v1/tenants/{slug}/entitlements`; service accounts and token usage are shown to a lead only.

How many organizations an account may found itself is not a plan quota but the server setting `TENANT_MAX_ORGANIZATIONS_PER_USER` (default `10`; `0` means only the operator creates organizations).

#### Maintaining plans in the interface

In **Platform administration**, **Manage plans** opens the **Plans** page. <!-- REQ-056 AK-45 -->

- The list shows every plan with its key, selected quotas and the number of tenants using it. The default plan carries the mark **Default**. An empty value reads **same as instance setting**, a `0` reads **unlimited** or **budget off** — never "0".
- With **Create plan** you set the key (lower-case letters, digits, `_` or `-`, cannot be changed later), the name, optionally a description and the quotas. Leave a field empty so the server setting applies. Under every field you see how Kamerplanter will apply the value.
- Editing saves only what you changed. **Make this the default plan** gives new tenants this plan; the previous default loses the mark. You create a new plan first and mark it afterwards.
- You can delete only a plan that no tenant uses and that is not the default. Otherwise the bin is disabled, and its hint tells you why.

On a tenant's page (**Edit Organization**) the card **Plan and usage** shows the current plan and, per quota, limit and usage as a bar. Choose another plan there and confirm with **Assign plan** — a suspended tenant too. The `platform` tenant and a tenant being deleted offer no selector; the card tells you why. The row "AI calls per account and day" shows your own usage in that tenant, not a member's. Above the plan you also see which account owns the tenant.

The [API reference](../reference/api-reference.md#plaene-und-kontingente) describes the fields and codes of the API. <!-- Issue #2142 -->

!!! warning "Not yet implemented"
    The tenant page does not show the billing contact or a suspension reason yet; neither exists in the API yet either (internal reference: REQ-056 §5.3, §9.2).

!!! info "A deactivated tenant locks every member out"
    When you deactivate a tenant, no member can reach it any more — not in the app, not with an API key, not from an MCP client. To its members it then looks like a tenant that does not exist. If it was their personal garden, they only see the shared plant catalogue. The memberships and all data are kept: when you reactivate the tenant, every member immediately has their previous access with the same role again. You yourself keep administering a deactivated tenant here in the admin area. While it is deactivated, its background jobs pause as well: no new tasks or reminders are created, no Home Assistant, weather, climate or InvenTree data is fetched for it, its actuators follow no schedules or rules any more but are driven to a safe state (safety rules keep firing; valves, pumps, heaters and lights are switched off, the exhaust fan keeps running), and its members' daily e-mail digest contains nothing about it. Retention periods and deletions keep running. <!-- Issue #2105, #2166, REQ-056 §5.2 -->

!!! warning "Deleting a tenant: only after a grace period, cancellable until then"
    When you delete a tenant, the deletion is only **scheduled** at first: the tenant shows the state **Deletion scheduled** with the deletion date, is closed for every member at once, and every member receives an email with the date — until then they can save their own data through the data export. The grace period is `RETENTION_TENANT_ERASURE_GRACE_DAYS` days (default 90). Until the deletion date you can undo everything here with **Cancel deletion** and your password: the tenant is back in the state it had before the deletion, with every membership unchanged. If you had deactivated it before, it stays deactivated after the cancellation — also when its own management cancels the deletion; only you lift the deactivation, with the active switch. Only you can schedule the deletion of a deactivated tenant, not its management. A deletion scheduled before this rule can only be cancelled by you; the tenant is active afterwards. The active switch and deleting again are locked meanwhile. Only once the grace period has ended does the state change to **Being deleted** and the actual deletion begin — from then on nothing can be undone. With `RETENTION_TENANT_ERASURE_GRACE_DAYS=0` the instance deletes at once as before. <!-- Issue #2123 -->

    An organization in the state **Orphaned** has nobody left who can administer it: the last person with the management right requested their account's deletion and no lead was left to take over. The state is set at the request, not only when the account is finally deleted. The organization runs into the same grace period and is deleted afterwards; this cannot be cancelled. You are notified by email when an organization becomes orphaned. <!-- Issue #2134, #2166 -->

!!! danger "Once the grace period has ended, the deletion is irreversible"
    Once the grace period has ended, the deletion first deactivates every membership, then removes its contributed recognition vectors, its object storage (photos, attachments) and every domain record it holds — sites, plants, planting runs, diary entries, tasks, tanks, sensors and every other location-bound record — and finally the tenant record itself. Harvest and treatment documentation is exempt: those records are kept for several years but pseudonymized. The law requires this only of cultivation associations (KCanG section 26) and professional users of plant protection products (PflSchG section 11); Kamerplanter applies the period to every tenant. This action cannot be undone. Beforehand you can save the whole tenant as an archive — also during the grace period (see [Exporting and importing a tenant](../deployment/tenant-export-import.md)); every member additionally saves their own data through the personal data export. <!-- Issue #1769, #2123, #2138 -->

    A confirmation dialog additionally requires you to re-confirm before the deletion runs: enter the tenant's slug and, if your account has a local password, your current password — if it has none and you sign in through Google or a generic OIDC provider, you instead click **Sign in again**; only for an account signed in exclusively through GitHub/Apple, click **Send code by email** and enter the confirmation code it mails you. If the entered slug does not match, the action reports `422`; if the password, fresh sign-in, or code is missing or wrong, it reports `401` — in all cases the tenant stays unchanged. A service account cannot perform this action, and neither can signing in with a personal API key instead of a signed-in session. After five wrong confirmations the system locks the confirmation for 15 minutes — repeated failures double the wait time up to 4 hours (`429`, the message states the wait time); the same budget applies account-wide to confirming an account deletion, an email change, and a password change too. <!-- Issue #1791, #1813, #1814, #1816, #1815, #1841 -->

    The action answers `202 Accepted` (formerly `200` or `204`): it only accepts the deletion and creates the deletion record; the interface reports "Deletion scheduled for …". Once the grace period has ended, the daily run deactivates every membership — the deletion itself then runs in the background in a worker, in small batches with a continuous heartbeat. When the response arrives, nothing is deleted yet; the interface reports "Deletion accepted". If a step fails or something is left over, you no longer see it as an error (`500`/`502`) on the action: the deletion stays recorded, the daily retry run resumes it automatically, and after the third unsuccessful attempt the system raises an operator alert (log event `tenant_erasure.escalated`). If a deletion is already running for the tenant, a second attempt reports a conflict (`409`). <!-- Issue #1792 --> If the instance is not correctly configured for tenant deletion, it reports `503` — in this case nothing was changed.

### Exporting and importing a tenant

You save a single tenant as an archive and bring it back as a **new** tenant — in this or in another installation. The tenant's lead with management or you as a platform admin may export (you also for a suspended or orphaned tenant); only you may import. The archive holds no e-mail addresses, no credentials and no integration secrets. The runbook [Exporting and importing a tenant](../deployment/tenant-export-import.md) shows how. <!-- REQ-056 §8 / Issue #2138 -->

In the interface you export in the **Export** tab of the garden settings. You start an import through the "Import a garden" card; the same page lists every earlier pre-check and import with origin, state and the admins involved. <!-- REQ-056 §15 / F-33 -->

---

## Resolving duplicate catalogue entries {#duplicate-catalogue-entries}

The shared catalogue applies to all gardens. Two entries with the same name make it ambiguous: when a garden moves, it is not clear which entry is meant. Kamerplanter therefore refuses a second shared entry with a taken name and names the existing one. Letter case and blanks at the ends do not count. <!-- REQ-001 §3 / Issue #3393 -->

The rule covers cultivars, substrates, phase sequences and their entries, lifecycles, growth phases, nutrient plans, workflow phases and task templates. A garden's own entries are not affected: they may be named as the garden likes.

If there were entries with the same name before the update, Kamerplanter leaves them as they are. You find them in [platform administration](#opening-platform-administration) on the **Duplicate catalogue entries** card, per catalogue with the details in which they differ:

1. Compare the entries. For entries without a name of their own the card says what belongs to them, for example how many growth phases.
2. Give one of the entries another name with **Rename**. Only the name changes, for all gardens; display names in other languages stay. For substrates you change the German name.
3. You resolve lifecycles, growth phases and entries of a phase sequence with **Remove**. Their links in the catalogue go with them, for a growth phase its climate and nutrient targets and its transition rules, for a lifecycle all its growth phases. The confirmation states the number and date of the entry that goes.

Once everything is resolved, the card reports "No two shared catalogue entries have the same name."

!!! warning "Removing is final"
    You get a removed entry back only from a backup. As long as other entries refer to it, nearly always those of gardens, Kamerplanter refuses to remove it and states their number, but no gardens. Remove the other entry then, if nobody refers to that one. For a growth phase, a garden's own climate and light targets and control profiles, watering intervals of cultivars (also of shared ones, which you can change yourself) and tasks waiting for the phase to begin count as well: they would all lose their phase.

!!! tip "Restart after cleaning up"
    Kamerplanter sets up the protection against two simultaneous creations at startup, and only for catalogues without duplicates. Restart the backend once after resolving them.

If you rename a shipped entry, it is yours from then on: restarts and updates change neither its name nor its content nor what belongs to it, such as the phases of a sequence or of a nutrient plan. Changing the letter case is enough. Improvements an update brings for the entry no longer reach it. A shipped entry whose name you did not change is aligned with the shipped data at every start.

!!! note "Your own entry with the name of a shipped one"
    If you created a shared entry that has the name of a shipped one and only differs in letter case (such as "San marzano" for "San Marzano"), it stays your entry: startup and update change nothing about it. The shipped entry is not added, because the name is taken; shipped data that needs it uses yours. If you want the shipped one, give yours another name and restart the backend. The log lists such entries as `seed_name_held_by_own_entry`.

    If your entry is named exactly like a shipped one, it counts as the shipped one, also when you create it after the update: the next start can bring it in line with the shipped data.

---

## Public plant profiles {#public-plant-profiles}

A garden can show the profile of a plant without sign-in: to everybody who has the link, or to everybody. You decide for the installation whether that is possible, and you can block a single profile. <!-- REQ-055 §9.5, F-42 -->

### Preparing

- **Allow or switch off:** with `SOCIAL_PUBLIC_PROFILES_ENABLED`. Left empty, it is on in full mode and off in light mode. When you switch it off, no profile can be seen any more; after you switch it on again, each garden chooses its level anew.
- **Restart all instances after a change:** the switch is one for the whole installation. If a single backend starts with the switch off, all others show no profiles either, until you give all of them the same value and restart them. The log then says `public_profiles_on_without_a_period` once.
- **Take reports:** put your address into `OPERATOR_CONTACT_EMAIL` and set up mail delivery. Only then do the profiles show the link **Report a problem**. Without it you learn about abuse only in other ways. At most 20 reports about one address and 200 in all arrive per day. Everybody shares these limits: whoever uses them up on purpose prevents further reports until the next day. When the overall limit is reached, the log says `profile_reports_used_up`.
- **Protect secret links:** the link of a profile "for everybody with the link" contains its secret part. Kamerplanter and the web server of the interface write it to no log. Your ingress or reverse proxy may: switch off the access log for `/p/` and `/api/v1/public/plants/` there, or shorten the addresses.
- **Your own reverse proxy:** forward `/p/` to the frontend like every other page.

!!! danger "Light mode: do not put the whole application on the internet"
    In light mode nobody signs in. Whoever reaches the application can read and change everything. If you show public profiles there, make only these paths reachable from the internet: `/p/`, `/api/v1/public/` and the static files of the interface (`/assets/`). Your reverse proxy must refuse everything else.

All settings are listed under [environment variables](../reference/environment-variables.md).

### Block a profile

1. Open [platform administration](#opening-platform-administration) and there the card **Public plant profiles**.
2. Paste the link of the profile and click **Find**.
3. Choose a reason and click **Block**. In full mode you confirm your sign-in.

Nobody outside the garden sees the profile and its pictures after that; a browser can still show a picture it has loaded for five minutes. The garden keeps the profile and can edit or delete it. Reason and time are in the log, without free text.

With **Lift the block**, what the garden chose applies again; the profile can be public at once. If it was paused or archived before the block, it stays so. If the garden deleted the blocked profile, it stays in the list: as long as the block stands, a new profile of this plant is blocked too.

---

## Linked accounts {#linked-accounts}

Later, a garden will be able to link an account at another service such as Mastodon, for a plant or for itself. Kamerplanter already keeps the credentials for that safe. <!-- REQ-055 §12, F-46 -->

!!! warning "Not yet implemented"
    The way to link an account is still missing. Leave `SOCIAL_ENABLED` at `false` until then.

- **Key:** The credentials are encrypted with a key of their own, which Kamerplanter derives from `FERNET_KEY`. With `SOCIAL_FERNET_KEY` you set one instead; it must differ from `FERNET_KEY`. Without a valid key, backend and worker do not start while `SOCIAL_ENABLED=true`.
- **Limit the servers:** `SOCIAL_INSTANCE_DENYLIST` blocks single servers, `SOCIAL_INSTANCE_ALLOWLIST` admits only the ones you name. Servers in your own network need `SOCIAL_ALLOW_PRIVATE_INSTANCES=true`; in the Helm chart the NetworkPolicy must then allow the way there too. The machine Kamerplanter runs on always stays blocked.
- **Backend and worker** need the same values for all these settings. The Helm chart sets them for both under `social`; `SOCIAL_FERNET_KEY` belongs in the Secret `kamerplanter-secrets`. The Compose files that come with Kamerplanter do not pass them on: they run in light mode, where no account can be linked.

### Change the key {#change-the-social-key}

If no key opens the credentials any more, every account has to be linked again. This is how you keep them:

1. Generate a new key, best as described for `FERNET_KEY` in the [environment variables](../reference/environment-variables.md).
2. Put it into `SOCIAL_FERNET_KEY`. If there is one already, put the new one in front: `new,old`. With several instances, see the note below. Leave `FERNET_KEY` as it is and restart backend and worker.
3. Wait for the next night. At 05:55 UTC `retention.purge_social_connections` encrypts everything again with the new key.
4. Look for `retention.purge_social_connections.done` in the worker's log. Only when it says `unreadable=0`, remove the old key or change `FERNET_KEY`. Use yet another new key for `FERNET_KEY`, not the one in `SOCIAL_FERNET_KEY`: with the same one, backend and worker do not start. Then restart both again.

!!! warning "Several instances"
    If you restart instances one after the other, an old one cannot open what a new one has already encrypted with the new key. So take two steps: first set `old,new` and wait until all instances of backend and worker run with it. Then set `new,old` and restart all of them again.

    For the first key of your own this does not work, because the derived one always comes last. Stop all instances for that, then start them together.

!!! danger "Do not change `FERNET_KEY` without these steps"
    Without a `SOCIAL_FERNET_KEY` of their own, the linked accounts depend on `FERNET_KEY`. If you change it directly, their credentials are lost. Other secrets that `FERNET_KEY` protects have to be entered again after a change anyway.

---

## Release Home Assistant entities {#release-home-assistant-entities}

Kamerplanter is connected to exactly **one** Home Assistant instance — yours, with your token — and uses it for all tenants. So that a tenant cannot reach your household's door contacts, presence sensors or switches, you release to each tenant only the entities it is meant to use: as a sensor, actuator, weather source or notification target. <!-- Issue #2112 -->

1. Open **Platform administration** and pick the tenant in the **Organizations** table.
2. The **Home Assistant entities** section lists every entity of your instance with its release state. Narrow it down with the search and the **Released only** switch.
3. The switch next to an entity releases it or withdraws the release.
4. Notification services (for example `notify.mobile_app_phone`) are not in the list. Enter them below under **Release entity by ID**.

What a release does:

- Members see only released entities in the pickers — and only if they hold the **Technical** scope in the tenant.
- Anyone entering an entity that is not released gets an error message; nothing is saved.
- If you withdraw a release, sensors and actuators stay, but Kamerplanter no longer reads or switches the entity for this tenant. An actuator then falls back to the manual task, as during a Home Assistant outage.
- An entity Home Assistant no longer reports stays in the list, marked "no longer in Home Assistant", until you withdraw the release.

!!! info "Existing assignments stay valid after the update"
    When you update to this version, Kamerplanter automatically releases every entity a tenant already uses to that tenant. You see and change these releases here like any other. A notification target a user entered in their settings counts for every tenant they are a member of — check those releases if you run several tenants.

!!! warning "One instance for all tenants"
    These releases limit what a tenant can use. They do not turn one instance into separate instances: events and notices Kamerplanter sends to Home Assistant all still arrive in your instance. Running tenants of other people needs a Home Assistant connection per tenant, which does not exist yet.

---

## User Management

In the **Users** table of **Platform administration** you can:

- View all user accounts on the platform
- Lock or deactivate user accounts
- Grant the platform role **admin** (a membership with the role Lead in the `platform` tenant)
- Trigger password resets for users
- Process GDPR requests (data deletion, data access)

!!! note "GDPR requests"
    Data subject rights under GDPR Art. 15–21 are available to users via the self-service API at `/api/v1/privacy/`. As a platform admin, you can view and process requests in the admin area. See [Privacy (GDPR)](privacy.md) for details.

!!! note "Verifying an email or reactivating an account requires your own confirmation"
    If you change whether a user's email address counts as verified, or whether the account is active (marking it verified, withdrawing the verification, reactivating or deactivating it) in the edit-user dialog, you additionally confirm with your **own** current password — if you don't have one, you instead sign in again with your sign-in provider, or, only if you sign in exclusively through GitHub or Apple, have a code sent by email. Reason: a verified email address lets sign-in providers link to this account automatically (see [Account & Sign-In](account.md#signing-in-with-google-github-or-another-provider)) — a hijacked admin session could otherwise mark someone else's account as verified under a victim's address. Withdrawing the verification matters just as much: an unverified account is what the daily clean-up removes, and a deactivated one cannot sign in — so these changes are step-up acts too, and an API key is refused (`403`). An account whose verification an administrator withdrew is **never** removed by the clean-up of unconfirmed accounts. Renaming and re-saving unchanged values require no additional confirmation. After too many failed attempts, the same lockout as described below for account deletion applies (15 minutes, doubling up to 4 hours, `429`). <!-- Issue #1857, #1992 -->

!!! note "Deactivating a tenant, changing a role and removing a member ask for your own confirmation"
    When you deactivate or reactivate a tenant, change a member's role (also from a user's tenant section) or remove a member, you confirm with **your own** current password — if you have none, you sign in again at your identity provider instead, or, only when you sign in exclusively through GitHub or Apple, have a code e-mailed. Reason: each of these can lock members out of a tenant or take their lead role away. Renaming and re-sending an unchanged value need no confirmation.

!!! note "Adding a user to a tenant asks for your own confirmation"
    When you add a user to a tenant — from the tenant view as well as the user view — you confirm with **your own** current password (without a local password: a fresh sign-in at your provider, or, for GitHub/Apple only, a code by email). Reason: whoever receives the lead role in the `platform` tenant is a platform admin, and in any other tenant the membership gives access to its data. You cannot add yourself to the `platform` tenant. Every add is written to the security audit (`GET /api/v1/admin/platform/security-audit`; kept two years) — as is every role, scope and removal change, every deactivation, reactivation and change of an account's email verification, and every suspension, reactivation, deletion and cancelled deletion of a tenant. <!-- Issue #2106, #2111 -->

!!! note "Who may register"
    Whether anybody can register, only with an invitation or nobody, you decide as the operator with `REGISTRATION_MODE` (`open` is the default; see [Environment variables](../reference/environment-variables.md)); `REGISTRATION_ALLOWED_DOMAINS` additionally limits registration to certain email domains. A pending email invitation for exactly the address opens registration for `invite_only` and despite the domain list — not for `closed`. Existing accounts sign in in every mode. <!-- Issue #2132 -->

!!! note "Member limit and platform ceiling"
    Every tenant has a member limit (`max_members`). It can be at most the platform ceiling `TENANT_MAX_MEMBERS_CEILING` (default 50, see [Environment variables](../reference/environment-variables.md)) — for you as a platform admin too. Once a tenant is full, adding a member is refused before you are asked for your confirmation. If you lower the ceiling, tenants holding more members keep all of them; only new joins are refused. The platform tenant is not exempt. <!-- Issue #2133 -->

!!! warning "Review platform leads that joined through unchecked invitations"
    Until #2084 nobody checked who issued a lead invitation into the `platform` tenant; until #2180 acceptance did not check it either. Migration `v0089` only revokes **open** invitations — anyone who already **accepted** such an invitation is still a platform admin. To find these accounts: (1) call `GET /api/v1/admin/platform/security-audit?tenant_key=platform&limit=500` (also with the key of the platform row, if it has another one) and look for rows with `action: membership_added`, `via: invitation` and `new_role: lead`; `target_user_key` is the account that joined. The audit only exists since #2111 (migration `v0082`). (2) For older joins, read the accepted invitations straight from the database: `FOR t IN tenants FILTER t._key == "platform" OR t.is_platform == true FOR i IN invitations FILTER i.tenant_key IN [t._key, "platform"] AND i.role == "lead" AND i.status == "accepted" RETURN DISTINCT {account: i.accepted_by_user_key, issuer: i.invited_by_user_key, accepted_at: i.accepted_at}`. (3) For each account, check whether its issuer was a platform lead at the time; if not, demote or remove the membership in the admin area (with your confirmation, recorded in the audit). Kamerplanter does not change such memberships automatically. <!-- Issue #2180 -->

!!! danger "Deleting a user account is immediate and complete"
    A confirmation dialog requires you to re-confirm before the deletion runs: enter the **target account's email address** and your **own** current password, if your admin account has a local password — if it doesn't and you sign in through Google or a generic OIDC provider, you instead click **Sign in again**; only if you sign in exclusively through GitHub/Apple, click **Send code by email** and enter your own confirmation code; never the password of the account being deleted. If the entered email address does not match, the action reports `422`; if your password, fresh sign-in, or code is missing or wrong, it reports `401`. You cannot delete your own account this way (`403`). After five wrong confirmations the system locks the confirmation for 15 minutes — repeated failures double the wait time up to 4 hours (`429`, the message states the wait time); the same budget applies account-wide to tenant deletion, email changes, and password changes too. <!-- Issue #1813, #1814, #1816, #1815, #1841 -->

    Once confirmed successfully, the action answers `202 Accepted` (formerly `204`): the deletion is accepted, the user account is deactivated at once, all sessions end, the other members of its personal gardens are told right away (no grace period), and the full account erasure then runs in the background in a worker (see [Data Retention & Anonymization](../guides/data-retention.md)). When the response arrives, nothing is erased yet; the body names the erasure request (`erasure_key`), whose status you read from `GET /api/v1/admin/platform/erasures/{erasure_key}` (`completed` once everything is done). <!-- Issue #1949 --> An erasure request is persisted as proof — the same as when a user deletes their own account; it additionally carries a salted reference to you as the confirming admin, never your account key in the clear.

    If the erasure could not be fully completed — or a single external service could not be reached — the erasure request shows `partially_completed` and is automatically resumed by the daily retry run; you do not need to redo anything manually (the action no longer answers `500` or `502` for this). A second deletion attempt for the same account resumes the open request at once instead of waiting for the next run, and answers `202` again; while a run is still working on it, the action answers `409`.

    If a deletion for that account is already running (for example, through the daily cleanup for never-confirmed accounts), the action reports a conflict (`409`). If the instance is not configured correctly for account erasure, it reports `503` — in that case nothing was changed.

---

## Statistics

At the top of **Platform administration** you see four figures for the installation:

- **Active Users**
- **Total Users**
- **Active Organizations** (active tenants)
- **Memberships**

---

## OIDC Providers

Here you configure federated authentication providers (e.g. Google, GitHub, corporate OIDC instances). These settings apply platform-wide to all tenants.

You manage them on a page of their own: open **Platform administration** and click **Manage OIDC providers** in the "Sign-in providers (OIDC)" card (address `/admin/oidc-providers`). On the page you can:

- see every provider with its type, issuer URL, client ID, scopes, whether it is active and when its discovery document was last fetched
- **add** a provider (**Add provider**)
- **edit** a provider (pencil icon)
- **test** a provider (**Test**): it fetches the discovery document and reports four findings — scopes, provider type, signing keys and issuer — each as "OK", "Failed" or "Not applicable", with the reason the server names. The test needs no confirmation.
- **delete** a provider (trash icon)

A new provider starts **switched off**. It only shows up on the sign-in page once you switch it on.

!!! warning "Anything that affects who may sign in asks you to confirm again"
    A provider decides whom a sign-in belongs to: whoever can point a provider at a server of their own can sign in as any account whose address that server claims. So adding, deleting and every change except the display name and the icon asks you to confirm with your own credentials: your current password — or, without a local password, a fresh sign-in at your provider or the confirmation code that arrives by e-mail. When deleting, you also type the provider's short name. Switching a provider on **or off** needs the confirmation too: a disabled provider can no longer re-authenticate anyone, and the accounts linked only through it would fall back to the weaker e-mailed code. The form tells you before you submit whether your change needs the confirmation. A signed-in session with a personal API key cannot change providers at all.

    Known edge case: if you sign in **only** through the very provider you want to repair, and it is broken right now, you cannot sign in there again. Set yourself a local password beforehand. <!-- #1883, #1906 -->

!!! info "The client secret is write-only"
    The client secret is stored encrypted and never shown again — not in the list, not in the edit form. When you edit a provider, leave **New client secret** empty to keep the stored one; a new secret needs your confirmation. <!-- #1906 -->

!!! info "Fixed endpoints and the default tenant are set when you add the provider"
    **Advanced** in the add form takes fixed addresses for authorization, token, userinfo and key set, and the default tenant that new federated accounts join (see below) — that field only appears for the type **OIDC**. The edit form does not show these values; to change them later, use the REST API under `/api/v1/admin/oidc-providers` (`PUT`). It returns the default tenant in its response, and `"default_tenant_key": null` (or `""`) removes it again. The short name (slug) cannot be changed after adding either: it is part of the callback URL. <!-- #1906 -->

!!! info "What the default tenant does"
    If a default tenant (`default_tenant_key`) is stored on the provider, every account that is **newly created** on its **first** sign-in through that provider joins the tenant as **Viewer** — in addition to its personal garden. Existing accounts that only link the provider do not join. You can only store a default tenant on a provider of the type **OIDC**, i.e. your own identity provider: on Google, GitHub and Apple anyone can create an account, so anyone would get into your garden — Kamerplanter refuses that when you save. Kamerplanter also refuses an unknown tenant, the `platform` tenant and personal gardens when you save. Only an account whose email address the provider reports as verified can join. If the tenant is not active, being deleted or full at sign-in, or the provider did not verify the address, Kamerplanter skips the join (log line `oidc_auto_join_refused`) and the sign-in still succeeds. Every join is recorded in the security audit log. Setting or changing the default tenant requires your confirmation, because it decides who gets access to a garden automatically. <!-- Issue #2182, REQ-024 AK-09 -->

!!! info "Register the callback URL with the provider"
    Register exactly `{APP_BASE_URL}/api/v1/auth/oauth/{slug}/callback` as the provider's callback URL (redirect URI) — with the public address from `APP_BASE_URL` and the provider's short name (slug), e.g. `https://garden.example/api/v1/auth/oauth/google/callback`. Sign-in and the fresh sign-in that confirms an action use the same URL. While `APP_BASE_URL` is still the default `http://localhost:5173`, the provider refuses the sign-in. <!-- #1865 -->

!!! info "Two providers, the same identifier"
    A link belongs to exactly the provider it was made through. If another provider reports the same user identifier (`sub`), that is a different person — it is never signed in to the linked account. The update assigned older links to their provider where exactly one provider of their type existed. If two generic OIDC providers were already set up at that point, the assignment is open: the people concerned sign in once more through their verified e-mail address (or with their password). <!-- #1869 -->

!!! info "Deleting, re-creating and repointing a provider"
    **Deleting** a provider also deletes every link made through it (and its encrypted provider tokens) — otherwise a provider created later under the same short name (slug), possibly at another identity provider, would inherit them. The affected accounts keep their other ways in; whoever was signed in only through this provider signs in once through their verified e-mail address (or with the password) after the provider is re-created. The log event `oidc_provider.deleted` carries the count (`links_deleted`), no accounts. **Creating** a provider likewise removes links an earlier deletion left behind under that slug. **Repointing** `issuer_url` or `provider_type` deletes the stored discovery document in the same step: it belonged to the old issuer. Until the next fetch (every 6 hours, or `POST /api/v1/admin/oidc-providers/{key}/test`) the new issuer's endpoints are unknown — unless you set them yourself, run the test right after repointing. A fetched discovery document is accepted only if its `issuer` is the configured issuer and it contains `authorization_endpoint`, `token_endpoint` and `jwks_uri`. <!-- #1935, #1969 -->

!!! info "Sign-in checks the ID token"
    Signing in through a provider that issues an ID token checks the signature (keys from `jwks_url` or the discovery document), issuer, audience (`aud`), `nonce` and validity, and the `sub` must be non-empty and match the userinfo result. If the sign-in of a previously working provider fails with `provider_error` afterwards, look for the log event `oauth_login_refused` — its `reason` field names the failed check (`signature` or `jwks_unavailable`: keys unreachable or wrong; `iss`: `issuer_url` does not equal the provider's `iss`; `sub_mismatch`: userinfo and ID token name different people). The key set must be reachable over `https`. <!-- #1936 -->


!!! info "`https` addresses only; key fetch with a cache and limits"
    The form and the API accept `issuer_url`, `authorization_url`, `token_url`, `userinfo_url` and `jwks_url` (optional: pins the provider's key endpoint) only as `https` addresses and answers anything else with `422`. Only with the development switch `ALLOW_INSECURE_DEFAULTS=true` is `http` to `localhost`, `127.0.0.1` or `::1` allowed (local development against a provider on the same machine); `DEBUG=true` alone is not enough. A configuration you stored with `http` before this rule stays stored but is no longer contacted at sign-in: the sign-in ends with `provider_error` until you change the address to `https` — the test (`POST /api/v1/admin/oidc-providers/{key}/test`) names the reason. An update that repeats the old `http` field unchanged is answered with `422` too.

    The server does not fetch the provider's keys on every sign-in: it keeps them per provider for ten minutes in the memory of each worker and fetches them again when an ID token names an unknown key (`kid`) — at most once every ten seconds per provider. A fetch failure is remembered for 30 seconds only; after that the server tries again. Responses over 256 KiB are discarded, and a single unusable key in the set is skipped. If the provider's discovery document names a `jwks_uri` on an internal address (metadata service, private network), the server does not fetch it; a provider on your own network may publish its key set only on its own host — otherwise enter it yourself as `jwks_url`. In addition, sign-in refuses an ID token that is not valid yet (`nbf`, 30 seconds of tolerance, reason `nbf`) or was issued more than ten minutes ago (`iat`). <!-- #1987 -->

    The same rule applies to the token and userinfo endpoints, which receive the client secret, the authorization code and the access token: when they come from the discovery document, the server never dials them on a metadata or link-local address, and on a private address only on the issuer's own host; if you enter `token_url` or `userinfo_url` yourself, a private address is your choice, the metadata address never. The address of `issuer_url` is checked the same way before the discovery document is fetched. Their responses are capped at 256 KiB like the key set. A refused sign-in shows up in the log as `oauth_endpoint_refused` (reason e.g. `The token endpoint resolves to a blocked address.`); the browser sees `provider_error`. <!-- #2007 -->

!!! info "The test reports keys and issuer"
    Besides `scope_check` and `provider_type_check`, `POST /api/v1/admin/oidc-providers/{key}/test` returns two more findings so that you see a failing sign-in check before users meet it: `jwks_check` (`ok`, `jwks_url`, `key_count`, `skipped_key_count`, `key_ids`, `detail`) fetches the key set the way sign-in does and says whether that worked; `issuer_check` (`ok`, `configured_issuer`, `accepted_issuers`, `discovery_issuer`, `detail`) says whether the `iss` the provider announces is the one sign-in accepts. If it differs, `detail` names the announced value, which is the one to set as `issuer_url`. Both findings carry `applicable: false` when the provider issues no ID token (GitHub, or a provider without the `openid` scope). The test does not fill the sign-in's cache. When you **repoint** `issuer_url`, the API also clears the stored `authorization_url`, `token_url`, `userinfo_url` and `jwks_url` that the request does not name again — they belonged to the old issuer.

!!! info "Deleting and re-creating at the same time"
    A sign-in that is running while you delete a provider and create another under the same slug no longer writes a link or an account into the new provider: it ends with `provider_error` (`reason=configuration_changed`). Links now also carry the key of their configuration; older ones without a key are matched by slug as before. Creating a provider stores it switched off first, removes the slug's orphans and then switches it on; if two admins create the same slug at the same time, the second fails with `409` without deleting any of the first's links. <!-- #1987 -->

!!! warning "The provider type is limited to four values"
    Only `google`, `github`, `apple` and `oidc` are valid — lower-case. Anything else, including `GitHub` or `GITHUB`, is rejected with `422` on create and on update.

    The reason: sign-in reads the type character by character. A provider registered as `GitHub` used to be stored and was then served by the **generic OIDC branch** — GitHub's well-known endpoints were not used, the GitHub address lookup never happened, and nothing complained.

    `oidc` is the right value for any provider without special handling of its own (Keycloak, Authentik, Azure AD, Okta); its endpoints then come from the discovery document.

    For providers stored before this check existed, `POST /api/v1/admin/oidc-providers/{key}/test` reports the finding in its `provider_type_check` field (`ok`, `provider_type`, `known_provider_types`, `detail`). Existing entries are **not** rewritten automatically — correct them in the edit form (or with `PUT`).

!!! warning "GitHub requires the `user:email` scope"
    A provider of type `github` whose scope list contains neither `user:email` nor the parent scope `user` is rejected with `422` on create and on update.

    The reason: GitHub exposes whether an address is verified only through `GET /user/emails`, and that endpoint answers `403` without the scope. Without it **every** sign-in through this provider treats the address as unverified and an existing account is never linked automatically — until now the only trace was one log line per sign-in.

    Spelling matters: GitHub scope names are lower-case, so `USER:EMAIL` is rejected. Several scopes may share one entry (`"read:user user:email"`).

    For providers stored before this check existed, `POST /api/v1/admin/oidc-providers/{key}/test` reports the same finding in its `scope_check` field (`ok`, `missing_scopes`, `detail`). The test does not need a valid discovery document — GitHub publishes none, and the scope verdict is reported anyway.

See [Authentication](../api/authentication.md) for details.

---

## Enabling Plant Photo Identification

[Photo identification](plant-identification.md) is an optional feature that requires API credentials from a third-party service. As long as no key is configured, the backend reports `available: false` and the entire camera/upload UI remains hidden for all users.

The Pl@ntNet API key is an **instance-wide setting** — a single key applies to all users of the instance. The free tier allows 500 identifications per day across the entire instance.

!!! note "Platform admin required"
    Only users with the platform role **admin** can manage the API key. The setting applies platform-wide.

### Step 1: Obtain a free Pl@ntNet key

1. Open [my.plantnet.org](https://my.plantnet.org) in a browser
2. Create an account or sign in
3. Navigate to **Account** > **API key**
4. Copy the displayed API key

!!! warning "Non-commercial use only"
    The Pl@ntNet free tier is explicitly licensed for non-commercial use. For commercial instances review the terms of use at [my.plantnet.org](https://my.plantnet.org).

### Step 2: Enter the key via the Admin UI (recommended)

This is the **preferred method** — no pod restart required, no file changes, takes effect immediately.

1. Sign in as a platform admin
2. Open the **Settings** (click your profile picture in the top right)
3. Open the **Installation** group (under the **Operation** heading)
4. Go to the **Plant identification (Pl@ntNet)** section
5. Enter the copied API key in the **Pl@ntNet API Key** field
6. Click **Save**

The key is stored in masked form — it is never visible in plain text in API responses or logs. The field indicates whether the key is sourced from the database (UI entry), from an environment variable, or is not set at all.

**Optional: Test the key immediately**

After saving, click **Test Connection**. The backend sends a test request to Pl@ntNet and reports whether the key is valid and how many requests remain for today.

!!! info "Stored encrypted"
    Kamerplanter stores the Pl@ntNet key and the Home Assistant token encrypted with the instance's `FERNET_KEY`; the interface shows only the last four characters. Without a `FERNET_KEY` — possible only with the development switch `ALLOW_INSECURE_DEFAULTS=true` — they stay plaintext and the log reports `encryption_disabled`. <!-- #2113 -->

**Optional: Remove the key**

Click **Remove** to delete the database-stored key. If no environment variable is set either, photo identification is deactivated immediately.

---

### Alternative: Set the key as an environment variable

The environment variable `PLANTNET_API_KEY` remains fully supported — it is suitable for automated deployments, GitOps workflows, or when UI access is not used.

!!! warning "Priority: UI value takes precedence"
    If a key is stored in the database via the Admin UI, it **overrides the `PLANTNET_API_KEY` environment variable**. A key set via the UI takes effect immediately without a pod restart. The environment variable is only used when no database entry exists.

=== "Production / Kubernetes"

    Create a Kubernetes Secret and load it into the backend via `envFrom`. **Never** commit the key in plain text in `values.yaml`.

    ```bash
    kubectl create secret generic kamerplanter-secrets \
      --from-literal=PLANTNET_API_KEY="your-api-key" \
      --namespace kamerplanter
    ```

    Reference the secret in Helm values:

    ```yaml
    # helm/kamerplanter/values.yaml (excerpt)
    backend:
      envFrom:
        - secretRef:
            name: kamerplanter-secrets
    ```

    After the next rollout the backend automatically reads the key from the secret environment variable.

=== "Local dev (kind / Skaffold)"

    For quick testing without a Kubernetes Secret: add the variable directly to the `env:` block of the backend container in `helm/kamerplanter/values.yaml`. **Do not commit.**

    ```yaml
    # helm/kamerplanter/values.yaml (local only, do not commit)
    backend:
      env:
        PLANTNET_API_KEY: "your-api-key"
    ```

    Skaffold redeploys the change automatically.

=== "Docker Compose"

    Add the key to the `.env` file in the repository root:

    ```bash
    # .env (do not commit)
    PLANTNET_API_KEY=your-api-key
    ```

    Restart the stack:

    ```bash
    docker compose up -d
    ```

### Step 3: Verify activation via API

Call the status endpoint:

```bash
curl -s http://localhost:8000/api/v1/recognition/status | python3 -m json.tool
```

Expected response when the key is correctly set:

```json
{
  "available": true,
  "adapter": "plantnet",
  "daily_limit": 500,
  "remaining_today": 498
}
```

After successful configuration, the camera/upload function and the **Add by Photo** button in the species overview appear automatically in the UI. Users see the consent dialog the first time they use the feature — from that point on it is fully functional.

### Optional fine-tuning

The following variables do not usually need to be changed. They have sensible default values. A full description is available in the [Environment Variables reference](../reference/environment-variables.md#photo-identification-req-029):

| Variable | Default | Purpose |
|----------|---------|---------|
| `IDENTIFICATION_PRIMARY_ADAPTER` | `plantnet` | Preferred adapter (extensible) |
| `IDENTIFICATION_CONFIDENCE_AUTO_ACCEPT` | `0.85` | Threshold for "very certain" highlighting |
| `IDENTIFICATION_CONFIDENCE_MIN_SHOW` | `0.10` | Minimum confidence required to show a result |
| `IDENTIFICATION_MAX_IMAGE_SIZE_MB` | `10` | Maximum image size in megabytes |
| `IDENTIFICATION_RATE_LIMIT_PER_USER_DAY` | `0` | Max requests per user per day (`0` = adapter limit) |

### Privacy note

Photos are **not** stored on the Kamerplanter server — they are transmitted to Pl@ntNet (CIRAD/INRIA, France/EU) for analysis only and discarded immediately afterwards. EXIF metadata (GPS, camera model) is stripped before transmission. Each user must consent to image transfer once. Full details: [Privacy (GDPR) — Photo Identification](privacy.md#photo-identification-plant_identification).

---

## Enabling Pest Detection {#enabling-pest-detection}

[Pest detection](pest-detection.md) is disabled by default (`PEST_DETECTION_ENABLED=false`). As long as no adapter is configured, the backend reports `adapter: null` and the "Check for Pests" button remains hidden for all users.

!!! note "Platform admin required"
    Only users with the platform role **admin** can configure pest detection. The settings apply platform-wide.

!!! note "Phase 1 — Self-Hosted-First"
    In the current phase (Phase 1) two adapters are available: the local **symptom adapter** (`local_pest_symptom`, requires no external services or user consent) and the optional **cloud adapter** (Kindwise, requires user consent). A self-hosted direct detector using ONNX is being prepared for Phase 2.

### Adapter 1: Local symptom adapter (self-hosted, recommended)

The local adapter detects damage patterns and symptoms (webbing, honeydew, suction damage) directly on the instance — no third-party service, no privacy consent required from users.

**Enable via environment variables:**

```bash
PEST_DETECTION_ENABLED=true
PEST_DETECTION_SYMPTOM_ENABLED=true
PEST_DETECTION_PRIMARY_ADAPTER=local_pest_symptom
```

=== "Kubernetes / Helm"

    ```bash
    kubectl create secret generic kamerplanter-secrets \
      --from-literal=PEST_DETECTION_ENABLED="true" \
      --from-literal=PEST_DETECTION_SYMPTOM_ENABLED="true" \
      --from-literal=PEST_DETECTION_PRIMARY_ADAPTER="local_pest_symptom" \
      --namespace kamerplanter
    ```

    Reference the secret in Helm values:

    ```yaml
    # helm/kamerplanter/values.yaml (excerpt)
    backend:
      envFrom:
        - secretRef:
            name: kamerplanter-secrets
    ```

=== "Docker Compose"

    ```bash
    # .env (do not commit)
    PEST_DETECTION_ENABLED=true
    PEST_DETECTION_SYMPTOM_ENABLED=true
    PEST_DETECTION_PRIMARY_ADAPTER=local_pest_symptom
    ```

    Restart the stack:

    ```bash
    docker compose up -d
    ```

=== "Local dev (kind / Skaffold)"

    ```yaml
    # helm/kamerplanter/values.yaml (local only, do not commit)
    backend:
      env:
        PEST_DETECTION_ENABLED: "true"
        PEST_DETECTION_SYMPTOM_ENABLED: "true"
        PEST_DETECTION_PRIMARY_ADAPTER: "local_pest_symptom"
    ```

!!! warning "Prerequisite: inference service + few-shot index"
    The local symptom adapter classifies via **few-shot classification on a frozen DINOv2 model** (no separate, license-critical model). For the button to appear and return real findings, **two** steps are required:

    1. **Deploy the inference service** (the same service used for plant identification). Once reachable it answers `GET /pest/ready`. <!-- REQ-029-A -->
    2. **Build the few-shot index** — a one-time cold start that pulls ~30 CC0/CC-BY images per class from GBIF and indexes them as prototypes. **No GBIF credentials required** (public occurrence search):

        ```bash
        # in the backend container/environment, with the inference service reachable
        python -m app.migrations.acquire_pest_dataset --manifest pest_reference_manifest.json
        ```

        The script fetches images, filters each to CC0/CC-BY, indexes the DINOv2 prototypes in the inference service, and writes an **attribution manifest** (CC-BY compliance). **No images are persisted.** Also available as the Celery task `acquire_pest_dataset_task`.

    While the index is empty, `/pest/detect` returns "no findings" (not an error). The **direct detector with bounding boxes** (mode 1) is in preparation for phase 2 (externally blocked: model license sign-off + benchmark).

!!! tip "Preview only, without the inference service"
    To just preview the UI without an inference service, enable the demo adapter: `PEST_DETECTION_ENABLED=true` + `PEST_DETECTION_DEMO_ENABLED=true`. It returns clearly-labelled placeholder findings — never for real decisions.

### Adapter 2: Cloud detection (Kindwise — optional, requires consent)

The Kindwise cloud adapter transmits photos to the Kindwise service (Brno, Czech Republic — EU) for analysis. It is disabled by default and requires explicit user consent (consent purpose `pest_detection_cloud`).

!!! warning "Verify contractual requirements before activation"
    Before activating the cloud adapter, the following points must be clarified:
    - Sign a data processing agreement (DPA under GDPR Art. 28) with Kindwise
    - Confirm EU hosting guarantee and data retention period contractually
    - Empirically test the suitability of the `plant.health` product for your target pest classes (indoor)
    Detailed checklist: `spec/analysis/pest-detection-implementation-prep.md` §5.

**Enable via environment variables:**

```bash
PEST_DETECTION_ENABLED=true
PEST_DETECTION_CLOUD_ENABLED=true
PEST_DETECTION_CLOUD_API_KEY=your-kindwise-api-key
PEST_DETECTION_PRIMARY_ADAPTER=local_pest_symptom   # local remains default; cloud selectable as fallback or primary
```

The button appears automatically in the UI after the next backend restart. Users who want to use the cloud adapter are prompted for consent on first use.

### Checking the status

Call the status endpoint (tenant-scoped, JWT required):

```bash
curl -H "Authorization: Bearer <JWT>" \
  http://localhost:8000/api/v1/t/{tenant_slug}/pests/status | python3 -m json.tool
```

Expected response when an adapter is active:

```json
{
  "adapter": "local_pest_symptom",
  "pest_detection_enabled": true,
  "symptom_enabled": true,
  "detector_enabled": false,
  "cloud_enabled": false
}
```

If `pest_detection_enabled: false` or `adapter: null`, the button remains hidden in the UI.

### Optional fine-tuning

The following variables do not usually need to be changed. A full description is available in the [Environment Variables reference](../reference/environment-variables.md#pest-detection-req-044):

| Variable | Default | Purpose |
|----------|---------|---------|
| `PEST_DETECTION_ENABLED` | `false` | Master switch — feature on/off |
| `PEST_DETECTION_SYMPTOM_ENABLED` | `true` | Damage pattern detection (mode 2) on/off |
| `PEST_DETECTION_DETECTOR_ENABLED` | `false` | Direct detector (mode 1, Phase 2) on/off |
| `PEST_DETECTION_CLOUD_ENABLED` | `false` | Cloud adapter on/off |
| `PEST_DETECTION_CLOUD_API_KEY` | — | API key for the cloud adapter (Kindwise) |
| `PEST_DETECTION_PRIMARY_ADAPTER` | `local_pest_symptom` | Preferred adapter |
| `PEST_DETECTION_MAX_IMAGE_SIZE_MB` | `8` | Maximum image size in megabytes |

### Privacy note

- **Local adapter:** Photos do not leave the instance; no consent required; EXIF is removed before any processing.
- **Cloud adapter:** Photos are sent to Kindwise (EU); users must consent once for the purpose `pest_detection_cloud`; DPA contractually required; EXIF stripped twice (frontend + backend).
- Photos are never stored permanently — only the detection result and an anonymous image hash are retained.

See [Privacy (GDPR)](privacy.md) for details.

---

## Curating Reference Images for Plant Identification

The self-hosted plant identification (DINOv2) compares user photos against a stored **reference index**. If that index contains blurry, misidentified, or otherwise unsuitable images, recognition accuracy for the affected species deteriorates.

As a platform admin you can **deselect individual reference images** after a visual inspection — they are then excluded from recognition but remain in the system (soft delete, reactivatable at any time). The full guide including the coverage threshold (< 5 active images), API endpoints, and FAQ is available at:

**[Curating Reference Images](reference-image-curation.md)**

---

## Approving user pest photos (moderation)

On the [pest detail page](pest-detail.md), users can contribute their own photos for a pest. These images are **private** at first (visible only to that user's garden/tenant). As a platform admin you can **promote** especially good shots to be globally visible.

Moderation lives in [platform administration](#opening-platform-administration), in the **"Moderate contributed images"** card:

1. Select the pest in question.
2. You see all contributed images **across all tenants** with a preview, provenance (user/tenant/date) and status (private/global).
3. **Promote** sets an image to `global` — it then appears in the gallery for all users (served through a global, read-only delivery path that exposes promoted images only). **Demote** reverts it (with confirmation).

!!! tip "Deselect directly on the detail page"
    As a platform admin you can also curate images **directly on the [pest detail page](pest-detail.md)**: the **"Show deselected"** switch reveals deactivated images too, and per image you can **deselect** it (deactivate instead of delete) or **re-include** it. This applies to recognition reference images and to contributed images. Regular users only ever see active images. Deselecting is reversible; a pure gallery deselection leaves the recognition index untouched.

!!! note "Effect on AI recognition"
    When [pest recognition](#enabling-pest-detection) is active (`PEST_DETECTION_ENABLED=true`), a promoted image is additionally fed into the recognition index as a few-shot reference (`source=user_contributed`) — provided the pest has a recognition class (`detection_slug`). Only the embedding and its provenance are stored, **never the original image**. Demoting retracts the reference.

!!! warning "Data protection"
    Contributed images are removed completely when a user or tenant is deleted (document, image file, and its preview images). Location data (EXIF) is stripped on upload. If an image was ever promoted, the same deletion also removes the recognition vector computed from it from the recognition base — regardless of whether the promotion was still active or had already been reverted at the time of deletion. If the inference-service is unreachable or not configured on the celery-worker at that point, the deletion stays open, or a tenant deletion is refused, rather than leaving vectors behind — see [Setting Up Plant Identification](../deployment/inference-service.md).

---

## Frequently Asked Questions

??? question "Who can assign the platform-admin role?"
    The platform-admin role can only be assigned by an existing platform admin — directly via the API or in the admin area, confirmed with their password each time. During initial setup you create the first platform admin account on the server (`python -m app.migrations.add_platform_admin <email>`); the first registered user does **not** become platform admin automatically.

??? question "Can a platform admin view tenant data?"
    No, not the domain data. A platform admin sees administrative data across all tenants — that a tenant exists, its name, who is a member — but no plants, harvests or diaries of another tenant. For that they would have to be added there as a regular member. <!-- REQ-049 §2.5 -->

??? question "Is there a viewer role for the admin area?"
    Not yet. There is only the full platform role **admin**. A Viewer membership in the `platform` tenant does not open the admin area — not even read-only.

    !!! warning "Not yet implemented"
        A read-only role for the admin area (view statistics and tenant overviews, change nothing) is planned but not implemented. <!-- REQ-024 §1a.4 platform viewer, #2179 -->

??? question "Where exactly in the UI do I find the Pl@ntNet key setting?"
    Open the **Settings** (click your profile picture in the top right) → **Installation** group → **Plant identification (Pl@ntNet)** section. There you can enter, test, and remove the key. The setting is only visible to users with the platform role **admin**.

??? question "Can I also set the key as an environment variable instead of using the UI?"
    Yes. The environment variable `PLANTNET_API_KEY` remains fully supported and is suitable for GitOps workflows or automated deployments. Important: a key stored in the database via the Admin UI takes **precedence** over the environment variable and takes effect immediately without a pod restart.

??? question "What happens when the daily limit is exhausted?"
    The backend reports `remaining_today: 0`. The UI shows the message "Daily identification limit reached. Available again tomorrow." The limit resets daily at midnight UTC. All other features remain fully available.

??? question "Can I use a different recognition service instead of Pl@ntNet?"
    Currently Pl@ntNet is the only implemented adapter (`IDENTIFICATION_PRIMARY_ADAPTER=plantnet`). A phase-2 extension for local offline recognition (without a third-party service) is planned.

---

## See Also

- [Tenants & Gardens](tenants.md) — Tenant management as tenant-admin <!-- REQ-024 -->
- [Roles, Tenants & Visibility](../reference/roles-and-permissions.md) — Platform role versus garden role
- [Privacy (GDPR)](privacy.md) — Data subject rights and GDPR compliance
- [Authentication](../api/authentication.md) — JWT, OAuth2/OIDC, service accounts
- [Identify Plant by Photo](plant-identification.md) — End-user guide
- [Environment Variables](../reference/environment-variables.md) — Full variable reference
