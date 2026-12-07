# DC Catalog · administrator guide

Everyday tasks for the administrators of the DC01 Port Mapping Catalog. Viewers can read every page; only administrators change data, and every change asks for a reason and is written to the change log (History). Installation, backups and restores are in `docs/runbook.md`.

Labels are never typed: they come from where things are (`DC01-P03-IT07-FPP41-01` is pod P03, rack IT07, fiber panel at U41, position 01). Link IDs (L0298) never change.

## Users and roles

Admin → Users (`/users/`).

- Two roles: **viewers** read, **administrators** change data. Keep at least 2 administrators, so one can unlock or reset the other; the page warns before you leave only one.
- **Create user:** name, username and role; a temporary password is shown once. Give it to the person; they must replace it at their first sign-in (at least 12 characters).
- Row menu (⋯): reset password (new temporary password), change role, disable or enable (nothing is deleted), unlock (after 5 failed sign-ins an account locks for 15 minutes).
- The 2FA column shows who uses two-step sign-in.

### Default account

A fresh installation starts with one administrator, `admin` with password `admin` (the runbook's "Administrators" section). Sign in with it first, set a new password when asked, create the named administrators, then disable `admin` on Users (menu → Disable, with a reason). While `admin` still has its starting password, the sign-in page says so. The default account is created only on an installation with no users; it never comes back once users exist.

### API tokens

Other systems read the catalog through the read-only API (`/api/`; details in `docs/api.md`). A script signs in with a token, not a password.

- Admin → Users → the user's menu (⋯) → **API tokens** (`/users/`). **Issue token** with a name (for example "NMS sync") and a reason. The token is shown **once**; copy it into the other system then. Only its first characters are kept, so it can't be shown again.
- The token acts as that user, with that user's role, and can only read. Give each system its own viewer account and token.
- The list shows when each token was issued and by whom, when it was last used, and whether it is active. **Revoke** (with a reason) stops a token at once; disabling the user stops all of theirs. Issuing and revoking are recorded with your name.

## Two-step sign-in

Recommended for every administrator. Account menu (your initials) → Two-step sign-in (`/account/two-step/`).

1. Install an authenticator app on your phone (Microsoft Authenticator, Google Authenticator or similar).
2. Scan the QR code on the page (or type the key shown under it) and enter the 6-digit code the app shows. The page then says "Two-step sign-in: on".
3. From now on, sign-in asks for the code after your password. Wrong codes count toward the same 5-attempt lock.
4. To turn it off, enter a current code on the same page.
5. **Lost phone:** another administrator opens Users → ⋯ → Turn off two-step sign-in for your account, with a reason. You then sign in with your password and can turn it on again with your new phone.

## Re-patch a link

Moving one end of a trunk to another position, in under 2 minutes.

1. Open the position: from the rack elevation (`/racks/1/`), from Search (`/search/`) or from the rack's QR code on a phone.
2. On the link (`/links/L0298/`) choose **Edit link** (`/links/L0298/repatch/`), pick which end stays and choose the new far end from the list of spare positions of the same media.
3. Review, enter a reason and save. The old link is decommissioned, the new one gets the next link ID, both racks show it, and History records before and after.
4. On the new link's page choose **Cable labels** and print its two labels (see Cable labels).

The form refuses an occupied position, a different media or the same panel, with a plain message.

## Add or decommission a link

- **Add a link** between two spare positions (`/links/new/`): choose end B, status active or planned, the trunk details if known, and a reason.
- **Decommission** (`/links/L0298/decommission/`): the link stays in history and its positions become spare.
- **Planned links** (from Grow) become active with **Mark installed** on the link, or **Mark planned links installed** on the rack page for all of a rack's planned links.

## Trunk details and port status

- **Trunk details** on a link (`/links/L0298/details/`): cable ID, length, MPO polarity method, install date, note.
- **Port status** (`/ports/DC01-P03-IT07-FPP41-01-P07/status/`): free or in use follow the link; set **faulty** or **reserved** with a note when needed.
- **Override a port's mapping** (`/links/L0298/override/`) when one core is rerouted inside a trunk, with a reason; end it from the link page when repaired.

## Change log and revert

History (`/history/`) lists every change: who, when, what and why. Filter by user, date, rack, link or action, and open a change to see before and after.

- **Revert** a change from its drawer, with a reason. A revert is itself a change. Revert the newest change first; a revert that would break a rule (for example a position used again since) is refused.
- Adding racks, pods, panels, templates or the site build can't be reverted, because nothing is ever deleted.

## Bulk import

Import (`/import/`): upload a link list as `.csv` or `.xlsx` in the import format (`docs/import-format.md`, or download the template there). The dry run lists every error by row; nothing is saved until it is clean. Commit saves all rows or none, with a reason. An export of the link list re-imports with no changes.

## Exports

Exports (`/exports/`), for everyone: the link list (Excel or CSV, in the import format), the rack elevation grid in the old workbook layout (whole site or one rack), the rack drawing as PDF (one rack or a room), the utilisation report (`/utilisation/`) and the change log (CSV).

## Grow the site

Admin → Grow (`/grow/`) and Admin → Templates (`/templates/`).

- **Add rack:** room, rack code (the next free one is suggested), template. The preview shows the panels, positions, ports and labels that will be created and checks capacity before saving. The standard links can be created as planned when the network racks have room; otherwise add panels first.
- **Add pod** (`/grow/pod/`): 2 network racks and 9 IT racks from the standard templates, with the 75 links inside the pod as planned. Links to other pods and the telecom rooms are added by hand.
- **Add panel** and **Move** on a rack page: a free U and a panel template; labels follow a move and the old ones stay in history.
- **Templates:** rack templates (panels at U positions, each position's role in the standard cabling) and panel templates. Changing a template never changes racks already built from it.

### Empty installation

On a new installation, until DC01 is built, Home and the pages that need the site (Site, Utilisation, Exports, QR and cable labels, Grow) show "DC01 isn't built yet" instead of an error (S20).

- **Administrators** build it from that page: keep or change the reason and click **Build DC01**. It builds 4 pods and 2 telecom rooms (46 racks with their panels, positions and ports) from the standard templates, records the build in the change log and opens the site overview. Nothing is linked yet: import the link list next on Import (see Bulk import).
- **Viewers** see that an administrator has to build it.
- Once DC01 exists, Home opens the site overview. The button never appears again, and building twice changes nothing.

## QR labels

- Racks → Print rack QR labels (`/qr/labels/`): a sheet per room, the whole site or selected racks. Each rack has one QR code with its permanent ID. The **Cable labels** tab on the same page prints cable labels (see Cable labels).
- QR address (`/qr/address/`): the address in every QR code. Set it to the server's HTTPS address before printing; changing it later needs new labels.
- **Anyone with a label can view that rack (S18).** Each QR code opens the rack's public phone page (`/q/<key>/`, a random code per rack) without signing in: panels, positions, far ends, link IDs, port status and notes, read-only, with a **Sign in** button for staff. It opens only that rack; everything else (other racks, link pages, trace, search, exports) still needs sign-in. Keep the labels on the racks; a photo of a label is as good as the label.

### Cable labels

Two labels per link, one for each cable end (`/labels/cables/`, the **Cable labels** tab beside Rack QR labels). Both carry the link ID and the link line printed on both cable ends (`DC01-P03-NT01-FPP36-01 / DC01-P03-IT07-FPP41-01`), the media and trunk type, and an **End A** or **End B** tag so you know which end each goes on. Labels are worked out from where the link is now, so print new ones after a re-patch, a new link or a panel move.

- **Links:** type link IDs (`L0298, L0374`). This is also what **Cable labels** on a link page opens. A decommissioned link has no labels; a planned one needs the tick below.
- **Racks:** every link with an end in the ticked racks, each once. **Cable labels** on a rack page opens this for that rack.
- **Room:** every link with an end in the pod or telecom room, links to other rooms included.
- **Site:** every link (377 links, 754 labels).
- **Include planned links** adds planned links (for example from Add pod), marked **Planned**, so you can label cables before they are installed. Decommissioned links never print.
- **Start at label position** (1–24, left to right, top to bottom) finishes a part-used sheet.
- **Download PDF** gives A4 pages of 3 × 8 labels, 63.5 × 33.9 mm. Print at actual size (100 %), not "fit to page".

The 3 × 8 sheet is a placeholder until the label stock or label printer is chosen. To change it, edit `CABLE_LAYOUT` in `apps/catalog/labels_sheet.py` (label size, left and top margins, gap between columns) and the stock line in `templates/catalog/cable_labels.html`.

## Audit

Every six months, compare a sample of racks with their pages (at least 2 IT racks and both network racks per pod, and both telecom racks) and fix differences with re-patches, each with a reason. Physical changes made without updating the catalog are the main risk to its accuracy (PRD).
