# Navigation and Information Architecture: Review and Proposal

2027-01-01 · Status: **Approved and implemented (phases 0–3).** §6 is tracked as GitHub issues.

§2 and §3 describe the menus as they were before this work. §9 records the decisions, and §10 how the build differs from the proposal.

## 1. Summary

**The problem.** The event sidebar is one flat list for everyone. An event admin who is not a guest or reviewer sees up to 31 links, 16 of them in a single "Event Admin" section. An admin who is also a guest and a reviewer sees up to 41. Organisation admin has no menu at all: it is a row of buttons partway down the home page.

**The recommendation.**

1. **Split each event into two areas.** The *event area* is for taking part. The *Manage area* is for running the event, and only event admins see it. People with one narrow role, such as check-in volunteers, get their one or two links inside the event area instead.
2. **Merge overlapping pages.** The 23 admin pages in today's menu become 15.
3. **Show participants only what applies to them now.** A confirmed guest goes from up to 15 links to 7. On a phone, they get a bottom tab bar.
4. **Add an organisation Admin area** with three pages: Events, Emails and Settings.
5. **Fix six access problems first.** In these, the menu and the API disagree, or a page can't be reached (§3.1). For example, the check-in links disappear when registration closes, which is usually before the event starts.

Most of this is frontend work. URLs that appear in emails and notifications don't change.

**Decisions:** see §9.

**How this was reviewed.** The proposal came from reading the code: the menu, routes, pages and API permission checks. There was no usage data behind it, because the analytics ID in `App.js` is a Universal Analytics one and Google has shut that product down.

## 2. What exists today

### Who sees what

Counts assume every date window (applications, offers, registration, review) is open.

| Person | Links | Sections |
| --- | --- | --- |
| Signed in, no role | 7 | Overview, Applications, Registration |
| Confirmed guest | 15 | The above, plus Event App |
| Event admin | 31 | Overview, Applications, Registration, Event Admin, Programme, Communications, Registration Admin |
| Event admin, guest and reviewer | 41 | All of them |

### Problems with the structure

| # | Problem | Effect |
| --- | --- | --- |
| S1 | Taking part and running the event share one list. | An admin scrolls past their own "Indemnity Form" and "My Documents" to reach the admin section. |
| S2 | "Event Admin" has 16 links in no clear order. | "Review Assignment" and "Review Dashboard" are separated by "Invited Guests" and "Response List". Daily work sits beside one-off setup. |
| S3 | Sections follow permissions, not tasks. | Programme, Announcements and Check-in sit outside "Event Admin" because other roles can use them. Admins see "Invoices" twice. |
| S4 | Similar names for different things. | "Documents" and "My Documents"; "Event Roles" and "Organisers"; "Response List" and "Form Responses"; "Event Attendance" and "Check-in Console"; "Announcements" and "Announcements Admin"; "Profile" and "My Profile". |
| S5 | The participant menu ignores the person's status. | Everyone signed in sees "Offer" while offers are open, even without one. Everyone always sees "Invitation Letter" and "Indemnity Form". |
| S6 | The menu mostly ignores event type. | A journal, call or award shows Check-in, Badge Export, Programme Editor and Indemnity Form. Only the "Apply"/"Submit" label changes. |
| S7 | There is no way to switch events. | Moving between events means going back to the home page. |
| S8 | Organisation admin is hidden in page content. | Email settings, Organisation settings and Event groups are buttons between the upcoming and past events on the home page. |

### Smaller faults in the menu itself

- Links match exactly (`EventNav.js:35`), so nothing is highlighted on a sub-page such as a document template or form editor.
- Icons are chosen from the translated label (`EventNav.js:41`), so in French most links fall back to the generic list icon.
- "Menu", "Open menu" and "Close menu" in `EventHome.js` are not translated.

## 3. Problems to fix regardless of the redesign

### 3.1 Access

| # | What happens | Evidence | Fix |
| --- | --- | --- | --- |
| A1 | **Check-in, attendance and badge links disappear when registration closes.** A volunteer then has no link to check-in during the event. | `EventNav.js:150` requires `is_registration_open` | Remove that condition |
| A2 | **Treasurers can manage invoices but have no link to them.** | `invoice/api.py:143` allows treasurers; the menu doesn't check that role | Show Invoices to treasurers |
| A3 | **Registration admins see "Invoices" but the API refuses them.** | Same check; `is_event_treasurer` excludes registration admins | Hide the link from them, or allow them (§9, Q3) |
| A4 | **Comms officers and admins who aren't guests can't manage discussion spaces.** There is no link, and the API refuses to list the spaces. | `discussion/api.py:199` requires a confirmed guest | Also allow moderators to list and read |
| A5 | **An organisation admin who is attending an event can't reach organisation admin for the month before it.** The home page redirects them to that event every time, including when they click the logo. | `Home.js:436` | Redirect only on first arrival in a session |
| A6 | **Admins can't find past events they ran but didn't attend.** | `events/repository.py:41-56` returns upcoming events plus past *attended* ones | Also return events where the user has a role |

### 3.2 Pages nobody can reach, or that duplicate others

| Page | Finding | Proposal |
| --- | --- | --- |
| `/formManagement` | No links to it. Form Configuration does the same job. | Remove |
| `/profile-list`, `/viewprofile/:id` | No links to the list. It reads legacy responses only. | Remove |
| `/eventStats` | The same content as Dashboard. | Remove the route, keep the component |
| `/invitedGuests/create` | No links to it. It duplicates the form on Invited Guests, and on success redirects to `/invitedGuests`, which is treated as an event called "invitedGuests". | Remove |
| `/responseList`, `/tagConfig` (without an event) | Event pages routed with no event. | Remove |
| `AdminMenu`, `EventAppHome` | Unused components. | Remove |
| `/registrationAdmin` | No links to it. On legacy events it is the page for confirming registrations by hand. | Keep until legacy forms are retired (§9, Q6) |

## 4. Principles

1. **Separate taking part from running the event.** They are different jobs, even for the same person.
2. **Group by task, not permission.** Permissions decide whether a link shows, not where it goes.
3. **One subject, one link.** Different views of the same thing are tabs on one page.
4. **Show participants what they can act on now.** Hide the rest.
5. **Keep the admin menu stable.** Admins set things up before dates open, so admin links don't come and go with dates.
6. **The menu and the API follow the same rules.**

## 5. Proposed structure (recommended)

### 5.1 Header

```
┌──────────────────────────────────────────────────────────────────────────┐
│ ◉ Baobab    Indaba 2027 ▾                     Admin    EN ▾    Thandi ▾  │
└──────────────────────────────────────────────────────────────────────────┘
```

- **Event switcher:** events you run, then events you're attending or applied to, then "All events".
- **Admin:** only for organisation admins and event creators.
- **Your name:** Account, Public profile, Sign out. The public profile belongs to the person, not the event, so it moves here from the event menu. This also gives organisers who aren't guests a way to reach it.

### 5.2 Event area (everyone)

```
┌─────────────────────┐      Confirmed guest on a phone:
│ [Event] [Manage]    │ ←    ┌────────────────────────────────────────┐
│                     │ admins│                                        │
│ Home                │ only  │            (page content)              │
│ My ticket           │      │                                        │
│ Programme           │      ├────────┬─────────┬────────┬──────┬─────┤
│ Announcements       │      │ Home   │Programme│ Ticket │People│More │
│ Discussion          │      └────────┴─────────┴────────┴──────┴─────┘
│ People              │
│ My documents        │
│                     │
│ YOUR ROLE           │
│ My reviews          │
└─────────────────────┘
```

| Link | Shown when | Replaces |
| --- | --- | --- |
| Home | Always | Event overview |
| My application | Applications are open, or the person has one | Apply / Submit |
| My offer | The person has an offer | Offer |
| Registration | The person may register, or has | Registration Form |
| My ticket | Confirmed guest | My Ticket, **Indemnity Form** |
| Programme, Announcements, Discussion | Confirmed guest | The same |
| People (tabs: Everyone, My connections; "Scan badge" button) | Confirmed guest | Browse attendees, Connections, Scan Badge |
| My documents | Documents are available to them | My Documents, **Invitation Letter** |

- **Indemnity Form** can go because My Ticket already asks for the signature before it shows the ticket.
- **Invitation Letter** can go on new-form events. The form-system audit already decided that generated documents replace it. Legacy events keep the link.
- **My application** stays after applications close, so people can still see what they submitted.
- A guest who has finished registering sees seven links: the seven in the sketch above, without "Your role".

**"Your role"** holds links for people who help with the event but don't run it:

| Role | Links |
| --- | --- |
| Reviewer | My reviews (tabs: To do, History), including after reviews close |
| Registration admin or volunteer | Check-in |
| Treasurer | Payments |
| Programme editor | Programme editor |
| Comms officer | Announcements, Community |
| Form response viewer | Form responses |

Each role needs only one or two links, so a separate area would be an extra click for no gain. Event admins get these in Manage instead, apart from "My reviews", which is always personal.

### 5.3 Manage area (event admins)

```
┌─────────────────────┬────────────────────────────────────────────────────┐
│ [Event] [Manage]    │  Reviews                                           │
│                     │  ┌──────────┬────────┐                             │
│ Overview            │  │ Progress │ Assign │                             │
│                     │  └──────────┴────────┘                             │
│ SELECTION           │                                                    │
│ Applications        │                                                    │
│ Reviews           ◀ │                                                    │
│ Offers              │                                                    │
│                     │                                                    │
│ ATTENDEES           │                                                    │
│ Invited guests      │                                                    │
│ Payments            │                                                    │
│ Check-in            │                                                    │
│                     │                                                    │
│ EVENT CONTENT       │                                                    │
│ Programme           │                                                    │
│ Announcements       │                                                    │
│ Community           │                                                    │
│                     │                                                    │
│ SETUP               │                                                    │
│ Forms               │                                                    │
│ Documents           │                                                    │
│ Emails              │                                                    │
│ Team                │                                                    │
│ Settings            │                                                    │
└─────────────────────┴────────────────────────────────────────────────────┘
```

The first three groups follow the order an event runs in. Setup is last because it is used least once the event is under way.

| New page | Tabs or content | Replaces |
| --- | --- | --- |
| **Overview** | Statistics, plus a "needs attention" list (§6) | Dashboard |
| **Applications** | – | Response List |
| **Reviews** | Progress, Assign | Review Dashboard, Review Assignment |
| **Offers** | – | Offers |
| **Invited guests** | – | Invited Guests |
| **Payments** | – | Invoices (listed twice) |
| **Check-in** | Scan, Guest list, Badges | Check-in Console, Event Attendance, Badge Export |
| **Programme** | – | Programme Editor |
| **Announcements** | – | Announcements Admin |
| **Community** | Spaces, Reports (messages and people in one queue) | Reported messages, Reported people, and space editing that is only on the participant page |
| **Forms** | One list; each form has Edit, Preview and Responses | Form Configuration, Form Responses |
| **Documents** | Documents, Attendee data, Derived placeholders | Documents and two sub-pages behind buttons |
| **Emails** | – | Emails |
| **Team** | Access, Committees | Event Roles, Organisers |
| **Settings** | Details, Dates, Home page links, Tags | Edit Event Details, Resource Links, Configure Tags |

Two of these need explaining:

- **Team** joins two kinds of data. *Access* controls what people can do in Baobab. *Committees* is the public list of organisers, and people on it may not have an account. The tabs keep them apart, and each should say what it does in one line.
- **Settings → Home page links** covers venue maps too, because a resource link can point to an uploaded file.

### 5.4 By event type

Links that don't apply are hidden. The pages still work by URL.

| Link | Event, Programme | Award, Call | Journal |
| --- | --- | --- | --- |
| Applications, Reviews | ✓ | ✓ | ✓ ("Submissions") |
| Offers, Payments | ✓ | ✓ | – |
| Invited guests, Check-in, Programme, Community | ✓ | – | – |
| Announcements | ✓ | – | – |
| Setup group | ✓ | ✓ | ✓ |

Calls don't require offer dates, but the offer page has wording for them, so Offers stays.

### 5.5 Organisation Admin area

```
┌─────────────────────┬────────────────────────────────────────────────────┐
│ Events            ◀ │  Events                            [+ New event]   │
│ Emails              │  Deep Learning Indaba 2027                         │
│ Settings            │    Indaba 2027     Event    12–17 Sep   [Manage]   │
│                     │    Mentorship      Programme            [Manage]   │
│                     │  ☐ Show past events          [Edit groups]         │
└─────────────────────┴────────────────────────────────────────────────────┘
```

- **Events** extends the existing Event groups page, which already lists events by group and has a "Show past events" option. It adds a Manage link per event and the "New event" button.
- **Event creators** see only Events, limited to their groups. This needs an API change, because the list is for organisation admins only today.
- The four buttons on the home page go away.

## 6. Ideas that go further

Each has its own issue: [#1527](https://github.com/deep-learning-indaba/Baobab/issues/1527), [#1528](https://github.com/deep-learning-indaba/Baobab/issues/1528), [#1529](https://github.com/deep-learning-indaba/Baobab/issues/1529) and [#1530](https://github.com/deep-learning-indaba/Baobab/issues/1530), in the order below.

1. **"Needs attention" on Overview.** Short lines that link to the right page: applications with no reviewer, offers about to expire, unresolved reports, or a review form that hasn't been created. This would help admins more than any menu order, because it tells them where to go. I'd do this first.
2. **Counts in the menu.** Unresolved reports beside Community, and outstanding reviews beside My reviews.
3. **One page per person.** Today an attendee is spread over Applications, Offers, Invoices, Forms, Documents and Check-in. Answering "what is happening with this person?" means searching each one. A person page would show their application, reviews, offer, payment, registration, documents and check-in together.
4. **A single People list for admins.** This builds on the person page: one table, filtered by stage (applied, offered, accepted, registered, checked in), replacing Applications, Offers and Invited guests. It is the biggest simplification and the biggest risk, because those pages have different bulk actions. Build the person page first, then decide.

## 7. Alternatives

| Option | What it is | For | Against |
| --- | --- | --- | --- |
| **A. Tidy the sidebar** | Keep one menu. Regroup it, make sections collapsible, merge no pages. | Smallest change | Participant and admin links stay mixed. Still about 30 links, now partly hidden. |
| **B. Separate Manage area** *(recommended)* | §5 | Short menus for everyone. Each page has one obvious place. | Admins need one click to switch areas. Existing admins must relearn where things are. |
| **C. Menu by phase** | Plan → Apply → Review → Offer → Register → Event → After | Matches how an event runs, and teaches new admins | Forms, emails, tags and documents belong to every phase. Journals have no phases. |
| **D. People first** | §6, idea 4 as the main structure | Fewest pages | Largest rebuild. Doesn't help with setup or content. |

B takes the useful part of C, since its groups follow event order, and doesn't rule out D later. If B is too much for now, A is a reasonable first step: it uses the same groups, so none of the work is wasted.

I considered a search box or command palette and left it out. With 15 links it would cover for a menu problem that no longer exists.

## 8. Delivery

Each phase can ship on its own.

| Phase | Work | Size | Backend |
| --- | --- | --- | --- |
| **0. Fixes** | §3.1 access problems, §3.2 removals | Small | A4, A6 |
| **1. New structure** | Event and Manage areas, "Your role", event types, organisation Admin area, header. Existing pages move but don't change. | Medium | Event creators' event list |
| **2. Page merges** | Reviews, Check-in, Community, Forms, Team, Settings, Documents | Medium; one PR per page | One combined reports list (optional) |
| **3. Participants** | People page, status-based links, mobile tab bar, account menu | Medium | None expected |
| **4. Going further** | §6, in order | Large | Yes |

After phase 1 and before phase 2, Manage has 23 links. They are grouped and separate from the participant links, so this is still better than today.

### How to build it

- **Describe the menu as data.** Replace the conditional markup in `EventNav.js` with a list. Each entry has an ID, label key, icon, path, the paths that highlight it, area, group, event types and a `visible(user, event)` rule. This fixes the icon and highlighting faults, and gives the desktop menu and mobile tabs one source.
- **Work out the area from the page.** Every route belongs to one area, so a link or refresh always opens the right menu. For example, `/forms/:id` is in the event area and `/forms/:id/edit` is in Manage.
- **Keep the URLs.** Emails link to `/offer`, `/registration` and `/reviewlist`. Notifications link to `/event-app/...` and `/app/connections`. The tabs of a merged page are its original addresses, so `/reviewDashboard` and `/reviewAssignment` are two tabs of Reviews. Only pages that were removed redirect.
- **Keep permission checks per tab.** A merged page must hide tabs the person can't use. For example, a volunteer doesn't see Badges today, so Check-in must not show that tab to them.
- **Translate** every new label in English and French.

### Checking it

There are no frontend unit tests, so each phase needs a browser run as each role. `flask seed-agent` creates an organisation admin, event admin, reviewer, applicant, guest and plain user. Phase 0 should add the missing roles: registration admin, registration volunteer, treasurer, programme editor, comms officer, form response viewer and event creator. Check that:

- Every link a role sees opens without a permission error.
- Every page a role may use has a link.
- The same holds with registration and review closed, which would have caught A1.
- Old addresses redirect, and email and notification links still work.
- The menus work in French and on a phone.

A4 and A6 need backend tests.

## 9. Decisions

| # | Question | Decision |
| --- | --- | --- |
| Q1 | Separate Manage area (B), or tidy the sidebar (A)? | B |
| Q2 | Should admins land on Manage or the event home? | Manage from the switcher's "Events you run" and from Admin. Event home from everywhere else. |
| Q3 | Should registration admins have access to invoices? | No. The link is hidden, which matches the API. |
| Q4 | Do calls or awards use announcements? | No. The link is hidden for them. |
| Q5 | Replace the venue map field with resource links? | Already done separately |
| Q6 | Are any live events on legacy forms? | Yes. Legacy pages stay, but only events on legacy forms show them. |
| Q7 | Are "Selection", "Community" and "Team" the right names? | Yes |

## 10. How the build differs from the proposal

- **Legacy events** have two extra links: Registrations (`/registrationAdmin`) in Manage, and Invitation Letter for attendees. On other events, the legacy form editors redirect to Forms.
- **Switching form systems** is offered only on legacy events, and only towards the new forms.
- **Ticket, Programme, Discussion, People and Registration** are hidden from participants of calls, awards and journals, as well as the admin links in §5.4.
- **Public profile** is in the account menu only inside an event, because profiles belong to an event.
- **Guests who also applied** keep their application and offer links, so they can have more than seven.

The menu is defined in `webapp/src/navigation/eventNav.js`.
