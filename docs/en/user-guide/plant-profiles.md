# Plant profile

In the **Profile** tab you give a plant a page of its own and share it by link, for example with friends. You decide who may see it and what is on it.

---

## Prerequisites

- You have created at least one plant.
- **Growers** and **leads** can create, change and share a profile. Only a **lead** can delete it. **Viewers** see a profile that exists.
- Every plant has the tab, in [light mode](light-mode.md) too. There is nothing to switch on.

!!! info "You can show a profile only if your installation allows it"
    Whether people outside the garden can see a profile is decided by the person who runs your installation ([Public plant profiles](admin.md#public-plant-profiles)). In light mode it is off unless somebody switches it on. Then you can choose **Only in this garden** only, and the tab gives the reason.

---

## Three steps to the link

1. Open your **plants** in the side menu, choose a plant and then the last tab, **Profile**.
2. Choose **Create profile**.
3. Check the name. This is what the plant is called on the profile; nothing changes in your garden. Below it you choose how the plant sounds: **First person** or **matter-of-fact**. This applies as soon as the plant tells something on its profile; until then Kamerplanter remembers your choice.
4. Choose a level under **Who may see this?**.
5. Look at the preview. Nothing is saved up to here.
6. Choose **Copy link** or **Share**. This saves the profile, and from now on the people you chose can see it. If it stays in your garden, the button is called **Save** and there is no link.

The profile starts with the cover photo of the plant. Your photos, the waterings and everything else from the [history](plant-timeline.md) stay in your garden.

---

## Who may see this?

| Level | Who sees the profile |
|-------|----------------------|
| **Only in this garden** | Everybody who takes part in this garden |
| **Anyone with the link** | Whoever has the link, even if somebody passes it on. Search engines do not find it |
| **Everybody on the internet** | Everybody. Search engines show the profile only when you switch on **Search engines may show the profile** |

The third level is under **More options**. With **Change** next to the level you choose another one at any time.

**Others see:** name, species, cultivar, since when the plant has been here and until when it lived (to the month unless you choose otherwise), your texts, and the pictures and links you choose. **They never see:** sensor readings, fertilizer and notes. Your name and where you live appear only if you enter them yourself.

!!! tip "Look through your photos"
    Photos may show windows, street signs or people. Kamerplanter removes capture data such as the place where a photo was taken, but not what is in the picture.

### When Kamerplanter asks

Before others see a profile, Kamerplanter checks your texts: might they contain an address, the name of a person from your garden, an internet address or a conspicuous word? Then it shows you every place. **Keep as it is** leaves the text as it is, **Change texts** lets you adjust it.

If you later give your own species or cultivar a new name that raises such a question, the name is missing on the profile. The tab tells you; choose **Check names** there.

### Cannabis

Profiles of cannabis plants stay in the garden, because advertising cannabis is forbidden in Germany (KCanG section 6). If you change the species of a plant with a visible profile to a cannabis species, only your garden sees the profile from then on. If Kamerplanter wrongly takes your plant for cannabis, report it to the person who runs your installation.

---

## Sharing

- **Copy link** puts the link on the clipboard. If your browser does not allow that, select the link and copy it yourself.
- **Share** opens the share menu of your device. If there is none, the link is copied.
- **View profile** opens the page as others see it.

When you share a link of the level **Anyone with the link**, Kamerplanter asks until you allow it: **This is how the link looks in WhatsApp — ok?** With **Yes, ok** the name, description and photo are already in the chat. With **Just the link** only the address is there. Under **Your link** you change this at any time with **Show name, photo and text in chats**. What was sent already does not change.

---

## Changing the profile

With **Edit profile** you change pictures, texts, links and details. The title picture is large at the top of the profile: everybody who sees the profile sees all of it.

Under **More** you find:

| Action | What happens |
|--------|--------------|
| **Change address** | You choose the part of the link people can read, for example `mona-monstera`. The old link leads to the profile for about twelve more months, or you end it at once. You can do this three times in 30 days |
| **Create a new link** | The link so far stops working. Useful when it has reached somebody who should not have it. Only for **Anyone with the link** |

---

## Hiding, archiving or deleting

- **Hide profile** is the easy way back: the link shows nothing any more, only your garden still sees the profile. You can show it again at any time.
- **Archive profile** (under **More**) does not change who sees the profile; in your garden it is marked as an archive. When you take a plant out of the garden, this happens by itself. With **Take out of the archive** you undo it, as long as the plant is in the garden.
- **Delete profile** (under **More**, leads only) is final. You type the address of the profile and confirm that it is you. The plant, its photos and its history stay. The address is then blocked for 90 days.

---

## When others do not see the profile

The tab gives the reason:

- **"You chose …, but at the moment only your garden sees the profile."** Profiles were switched off in your installation for a while, or your garden came from an archive. Choose **Confirm again**.
- **The profile is blocked.** The person who runs your installation did that. Contact them. The block also holds for a new profile of the same plant.
- **"We do not know whether this was saved."** The connection broke while saving. Choose **Look again**, and the tab shows the level that is saved. If in doubt, choose **Hide profile**.

A **paused** profile is not hidden: it tells nothing new, but whoever could see it still sees it. **Continue** ends the pause. So far a profile can be paused only [through the API](../reference/api-reference.md#plant-profile).

---

## The hint about the profile

When a plant has a photo or has been watered, its page tells you that it can have a profile. The hint stays until you dismiss it or the plant has a profile. With **Not now** the hint disappears for this plant, on all your devices. Where the profile could not be shared, the hint does not appear at all: for cannabis, when your installation shows no public profiles, and when an earlier profile of the plant was blocked.

If you run the installation, you switch the hint off completely with `SOCIAL_NUDGE_ENABLED=false` ([Environment variables](../reference/environment-variables.md)).

---

## See also

- [History](plant-timeline.md)
- [Plant photo gallery](plant-photos.md)
- [Managing public plant profiles](admin.md#public-plant-profiles)
- [Profile through the API](../reference/api-reference.md#plant-profile)
