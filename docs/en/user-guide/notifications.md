<!-- REQ-030 -->
# Notifications

Kamerplanter can keep you informed about due care tasks, sensor alarms, tank levels, and other important events — not only when you open the app, but actively through one or more channels of your choice. This page covers the notification center and how to set up the four available delivery channels.

---

## Prerequisites

- A Kamerplanter account with access to **Settings → Notifications** (`/settings/notifications`)
- For the **Home Assistant** channel: an already configured Home Assistant connection (see [Home Assistant Integration](../guides/home-assistant-integration.md))
- For the **Browser Push** channel: a Kamerplanter instance with Web Push enabled (see [Setting Up Browser Push](../guides/browser-push-setup.md)) — your operator sets this up once
- For the **Apprise** channel: at least one valid Apprise URL for the service you want (e.g. Telegram, ntfy, Gotify)

---

## The Notification Center {#the-notification-center}

The **bell icon** in the top-right corner of the app shows how many unread notifications you have. Clicking it opens the notification list as a side drawer.

1. **Open** — Click the bell icon. The badge number refreshes automatically about once a minute.
2. **Read** — Clicking a notification marks it as read and opens the related page if one exists (e.g. the care overview for a watering reminder).
3. **Mark all as read** — Use the **Mark all read** button at the top of the drawer.
4. **Load more** — The list initially shows the newest 20 entries; use **Load more** to page further back.

Each card has a colored left border indicating urgency:

| Color | Urgency |
|-------|---------|
| Red | Critical (e.g. frost warning) |
| Orange | High |
| Blue | Normal |
| Gray | Low |

!!! note "Unread count is independent of the delivery channel"
    A notification appears in the notification center as soon as it is created — regardless of whether delivery through an external channel (see below) succeeded. This way you won't miss anything even if, for example, Home Assistant is temporarily unreachable.

---

## Always Up to Date: Notifications Follow Their Source {#always-up-to-date}

If the underlying task or care reminder changes, the matching notification in the center follows along automatically — you never have to clean it up yourself:

- **Rescheduled** — move a task to a later day, and its notification counts as done. On the new due day it is unread again.
- **Reassigned** — reassign a task to another member, and that person receives an assignment notification. If you created the task, you are still reminded of it yourself.
- **Deleted** — delete a task, and its notification disappears from the center too.
- **Completed** — complete a task, and its notification is automatically marked done and no longer counts toward the unread badge.
- **Watering interval changed** — change the interval of a care reminder (e.g. watering), and the existing reminder notification updates with the new date; no second, duplicate reminder is created for the same plant and reminder type. The same happens when the interval changes through a [phase change](care-reminders.md#giessintervall-mit-der-phase) or through learning, and when you postpone a care reminder with **Later**.
- **Care confirmed** — confirm a care task (e.g. via the care overview), and its notification is likewise marked done immediately. It stays read until the next care is due: then the same notification announces the new date and counts as unread again. In a shared garden it goes to whoever last confirmed in the care overview.

!!! note "Only the in-app center reacts immediately"
    This synchronization applies to the in-app notification center. Messages already delivered through an external channel (Home Assistant, email, browser push, Apprise) are not recalled or re-sent afterward — only the display in the center and the unread badge follow the change immediately. <!-- REQ-030 -->

### When You Are Reminded of a Task {#task-due}

A task appears in the center on the day it is due (calendar day in UTC), not when it is created. If you create a task that is due today or already overdue, it appears at once. Tasks without a due date create no notification. If you turned on the [daily digest](#email), due tasks are in the email too.

This applies to every task, whether you create it individually, from a workflow template, by cloning, or by spreading a bed task over its plants. Each task has its own entry.

| Task | Who is reminded |
|------|-----------------|
| You created, cloned, spread or accepted it, or started the workflow | You |
| It was waiting for a phase and is assigned to someone | The assignee |
| It was waiting for a phase and is assigned to nobody | Whoever changed the phase; after an automatic change, everyone who may edit tasks |
| Kamerplanter created it, for example for tank maintenance, the watering plan or switching a device by hand | The assignee, otherwise everyone who may edit tasks |

When one person completes the task, the notification is done for everyone. Anyone who has left the garden or may only view it is no longer reminded. Instead, Kamerplanter reminds the assignee or everyone who may edit tasks.

### Done Directly From the Notification

Care notifications (e.g. a watering reminder) additionally show a **Done** button on the card in the notification center. Clicking it:

1. confirms the underlying care task — the same as confirming it through the care overview,
2. marks the notification itself as read and done, so it immediately disappears from the unread badge. It becomes unread again, with the **Done** button, only when the next care is due. If you watered earlier, record it in the care overview.

This saves you the detour through the care overview: you confirm directly from the notification, in a single step.

!!! tip "A failure is automatically rolled back"
    If the confirmation fails (e.g. due to a connection problem), Kamerplanter automatically rolls back the marking and shows an error message — the **Done** button then stays visible so you can try again. If the care is not due yet, the message names the date instead, and the button disappears until then.

Plain task-due or task-assignment notifications without a care link do not currently show the **Done** button; you still confirm those through the task list.

### How Long Notifications Stay {#how-long-notifications-stay}

Kamerplanter tidies the center every night: read notifications disappear 90 days after you read them, unread ones after 180 days. This cannot be undone. Tasks, plants and recorded care are not affected.

Two exceptions make sure no reminder is lost:

- The care reminder of a plant stays until you remove the plant. Kamerplanter reuses it for the next date, even after a long watering pause in winter.
- The notification of an open task stays until the task is completed or skipped.

Both remain stored even if you leave the garden. If you delete your account, they are deleted.

---

## The Four Delivery Channels

Open **Settings → Notifications** to enable channels. Each channel can be toggled independently. If multiple channels are enabled at the same time, every notification is delivered to **all** enabled channels in parallel (there is no fallback to a "next" channel on failure — if one channel fails, the others still receive the message).

The status chip next to each channel shows **Available** or **Not configured**, depending on whether the channel is set up on the server side.

### Home Assistant

The recommended primary channel for users with smart-home integration. Requires your operator to have configured the backend's Home Assistant connection (see [Environment Variables](../reference/environment-variables.md#home-assistant-integration-req-005)).

Available options:

- **HA Persistent Notifications** — the message appears as a banner in the Home Assistant frontend (default: on)
- **Mobile Push (Companion App)** — sends to all companion app devices registered in Home Assistant (default: on)
- **Text-to-Speech (TTS)** — reads the message aloud through a selected speaker entity (e.g. `media_player.kitchen`); disabled by default and requires specifying the entity ID. For a summary you only hear how many tasks and plants there are

!!! info "Allowed targets"
    The text-to-speech entity ID must be a `media_player.*` or `tts.*` entity. Kamerplanter only calls services in the `notify` and `tts` domains of Home Assistant; any other value is rejected when you save. An invalid value saved earlier is no longer sent — correct it so the settings can be saved again.

Additionally, Kamerplanter fires a Home Assistant event you can use to trigger your own automations: `kamerplanter_notification` for every single message, `kamerplanter_care_summary` for the summary of several care reminders. The [Home Assistant guide](../guides/home-assistant-integration.md#care-summary) has an example.

!!! tip "Multiple reminders are bundled"
    If at least two plants are due in the morning, you get one summary in Home Assistant instead of many single messages. It has no button to confirm; you can complete the care in Kamerplanter. If only one plant is due, each of its reminders arrives on its own, with the **Done** button. In the Home Assistant frontend, a new summary replaces the one from the day before, and a single reminder removes it.

### Email

The email channel sends notifications to the **confirmed email address of your account**. You cannot enter a different address here; to use another one, change it in your account settings under “Change email address” and confirm it through the link. While your address is unconfirmed, Kamerplanter sends no emails, and the settings show a notice.

Choose the delivery mode:

- **Immediate** — every notification is sent as a separate email
- **Daily digest** — the notifications of the last 24 hours are bundled into a single email, 100 at most. This includes tasks that became due that day. Tasks that Kamerplanter reminds you of late appear only in the notification center.

Delivery uses the email channel configured by your operator — either an SMTP server (mail-sending server) or the Resend service (see [Environment Variables — Email](../reference/environment-variables.md#email)). If neither is configured, development mode only prints emails to the backend log.

### Browser Push (PWA)

Enables Web Push notifications directly in the browser or in the app when installed as a PWA (an installable web app) — even when Kamerplanter is not currently open. You activate this **per device**: click **Enable on this device** and grant the browser's notification permission.

!!! info "Requires operator setup"
    Browser push only works once your operator has provisioned a VAPID key pair (the cryptographic key for web push). If the channel shows **Not configured**, this has not happened yet — see [Setting Up Browser Push](../guides/browser-push-setup.md).

If the channel is not supported in this browser (e.g. an older browser) or you previously blocked notifications, the page shows an explanatory message instead of the enable button. Use **Disable** to remove this device's push registration.

A push registration always belongs to exactly one account: if someone else turns on push in the same browser, your account no longer receives messages through that device. **Logging out** removes this device's registration; after your next sign-in, turn push on there again if you want it. <!-- #2117 -->

### Apprise

Connects to more than 100 messaging services via the open-source [Apprise](https://github.com/caronc/apprise) library — for example Telegram, Slack, Discord, ntfy, Gotify, or Pushover. Enter one or more **Apprise URLs** (one per line), for example:

```
tgram://<bot-token>/<chat-id>
slack://<token-a>/<token-b>/<channel>
gotify://<hostname>/<token>
```

You can find the exact URL syntax for your desired service in the [Apprise documentation](https://github.com/caronc/apprise/wiki). Kamerplanter itself requires no additional operator configuration for this channel — you manage the target URLs entirely yourself in your notification settings. The one exception: a server in a private network (see below).

!!! info "Allowed services"
    For security, Kamerplanter only accepts Apprise URLs for Telegram (`tgram://`, `telegram://`), Slack, Discord, ntfy (`ntfy://`, `ntfys://`), Gotify (`gotify://`, `gotifys://`), Pushover (`pover://`, `pushover://`) and Matrix (`matrix://`, `matrixs://`). Other schemes such as `mailto://`, `json://` or `https://` are rejected when you save, as are several URLs on one line and addresses such as `localhost` or `169.254.x.x`. For Gotify and Matrix (and ntfy with your own server), Kamerplanter resolves the host name and rejects the URL if it points at such an address or cannot be resolved; addresses in private networks (such as your home network, `192.168.x.x`, `10.x.x.x`) are allowed in the single-user installation without sign-in; on a server with sign-in and several users only if the operator has allowed them. Otherwise Kamerplanter refuses them when you save and when it sends. A URL that was stored before this rule and is not allowed is no longer sent; remove it so the settings can be saved again.

!!! info "Saved URLs are shown masked"
    An Apprise URL contains the service's access key (for example the Telegram bot token). Kamerplanter therefore stores the URLs encrypted and, once saved, shows them only as placeholders, for example `tgram://****#1` — the service and the position, not the URL itself. Keep a masked line to keep that URL; delete it to remove the URL; enter a new URL on its own line. To change a saved URL, delete its line and enter the new one in full. Your data export likewise states only how many URLs are configured. <!-- #2113 -->

!!! warning "Operator prerequisite: install the Apprise package"
    The Apprise channel is active on the server by default, but requires the `apprise` Python package, which is not shipped automatically with the backend image. If it is not installed, the channel shows **Not configured** and test messages fail with "apprise package is not installed". The operator needs to add the package to the backend image (`pip install apprise`).

---

## Sending a Test Notification

After enabling a channel, you can verify it directly in the notification settings:

1. Enable the desired channel and save any related details (Apprise URLs, Home Assistant options, …).
2. Click **Send test** for that channel.
3. A success or error message appears as a brief notification (snackbar) at the bottom of the screen.

The test message itself has the lowest urgency level and does not appear in the notification center.

---

## Quiet Hours {#quiet-hours}

Under **Quiet hours**, set a daily time window (default: 22:00–07:00) during which Kamerplanter does **not deliver notifications through external channels** — the notification is still created and appears in the notification center, just without push, email, HA notification, or Apprise delivery during that window.

- **Sensor alarms** and **frost warnings** always ignore quiet hours and are delivered immediately through all enabled channels — these two types are hard-coded and cannot be turned off.
- The time zone for quiet hours is currently fixed to `Europe/Berlin`.

!!! warning "Not yet implemented"
    Notifications withheld during quiet hours are not automatically re-delivered through external channels once the window ends. You will see them in the notification center, but you will not receive a delayed HA push, email, or Apprise message for them. Automatic re-delivery after quiet hours end will be available in a future version.

---

## Batching and Escalation

### Batching

Kamerplanter combines the care reminders due in the morning into one message for email and Apprise, and for Home Assistant from two due plants on. Browser push arrives once per reminder.

If you turn **Batching** off, every reminder reaches Home Assistant on its own, with a button to confirm. The switch is on by default and only affects Home Assistant.

!!! warning "Not yet implemented"
    The **batching window** is saved but does not affect delivery yet.

### Daily Summary

Enabling **Daily summary** additionally sends you a once-daily overview of all pending and overdue care tasks through the selected channel, at the configured time.

### Escalation for Overdue Watering

If a watering reminder remains unconfirmed, Kamerplanter repeats it with increasing urgency. The days count as calendar days (UTC) from the day the watering is due — not from the day the reminder arrived, and not from the time of day:

| Time | Urgency |
|------|---------|
| +2 days overdue | High |
| +4 days overdue | Critical |
| +7 days overdue | Critical (final reminder) |

A reminder rises by at most one level per day. Every new watering starts over, and nothing escalates after the plant was watered. Only the plant's watering reminder escalates, not the morning due notice as well. If only the date moves, for example through dormancy, levels already sent are not sent again, and the remaining ones follow the new date.

These escalation days are fixed and currently not individually configurable; you can, however, turn escalation for watering reminders on or off entirely. There is no escalation for other reminder types (fertilizing, repotting, pest check).

---

## Frost Early-Warning {#frost-early-warning}

For your outdoor and greenhouse sites, Kamerplanter checks the current forecast after every fetch of new weather data — every six hours by default, depending on the [fetch interval](weather-services.md#fetch-interval-and-manual-fetch) your operator has set — and additionally once every morning, and proactively lets you know when a frost night is coming up — before the temperature has actually dropped. The notification names the site, the expected date, and the predicted minimum temperature.

- **Urgency:** High (orange) — it appears like any other notification in the [notification center](#the-notification-center) and is delivered through all your enabled delivery channels.
- **No repeat spam:** For the same frost night at a site, you receive the warning exactly **once**. Only a new or earlier expected frost date triggers a new notification.
- **Quiet hours apply normally:** Unlike sensor alarms, this frost early-warning is subject to your configured [quiet hours](#quiet-hours) — if it's created during your quiet hours, it initially appears only in the notification center.

!!! note "Prerequisites"
    The frost early-warning requires a [configured weather source](weather-sources.md) for the affected site and stored GPS coordinates. Without these, the warning simply doesn't fire — your existing reactive frost signal based on the currently measured temperature is unaffected.
    The source has to deliver a **forecast**: a public weather service or a weather entity from Home Assistant. Individually mapped Home Assistant sensors deliver measured values and raise no early warning — see [Weather sources: Home Assistant as a source](weather-sources.md#step-3b-or-use-home-assistant-as-a-source). <!-- REQ-046 -->

You can see the same forecast window and minimum temperature directly on the dashboard as well — see [Dashboard: Weather Forecast and Frost Early-Warning](dashboard.md#weather-forecast-and-frost-early-warning).

---

## Frequently Asked Questions

??? question "I enabled multiple channels — will I get every notification multiple times?"
    Yes, that's by design: if, for example, Home Assistant and Email are both enabled, you receive every notification through both channels. There is currently no "primary channel only" setting for individual notification types in the interface.

??? question "Can I choose a different channel for specific notification types than for others?"
    Not yet through the interface. You enable channels globally for all notification types. Finer control per notification type is prepared in the data model but not yet available in the notification settings.

??? question "Why does Home Assistant show 'Not configured' even though I use HA?"
    The channel checks your operator's backend configuration of the Home Assistant connection, not your personal HA instance. Contact your operator if this connection is still missing.

??? question "I see a notification in the center, but no push message arrived — why?"
    First check whether the notification was created during your configured quiet hours (see above) — in that case, it is intentionally shown only in the center. Otherwise, check the status chip of the relevant channel and send a test notification.

---

## See Also

- [Care Reminders](care-reminders.md) — the most common source of notifications
- [Weather Sources per Location](weather-sources.md) — a prerequisite for the frost early-warning
- [Dashboard: Weather Forecast and Frost Early-Warning](dashboard.md#weather-forecast-and-frost-early-warning)
- [Setting Up Browser Push](../guides/browser-push-setup.md) — VAPID setup for the PWA channel
- [Home Assistant Integration](../guides/home-assistant-integration.md)
- [Environment Variables](../reference/environment-variables.md) — reference for all channel configuration variables
- [Tasks](tasks.md)
