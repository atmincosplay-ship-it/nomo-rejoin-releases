# NOMO cloud sync

This is an adapter for the existing authenticated NOMO Worker. Keep the original routes, secrets and bindings. Do not deploy the adapter by itself.

1. Back up the Worker. Test on staging with a separate D1 database bound as CLEANUP_DB. Run account_cleanup.sql once for a new database and run cloud_sync.sql. Existing cleanup installations only need cloud_sync.sql.
2. Set NOMO_CLEANUP_SECRET to the registry secret and set a separate strong NOMO_PUBLISH_SECRET for the publishing PC. Everyone with the registry secret can download the full templates and change shared exclusions. Only use a private trusted registry. Keep passwords, cookies, API keys and sensitive session data out of the templates.
3. Include both adapter modules in the Worker deployment. If the original entry is saved as original.mjs, use this entry. Wrap each adapter once.

```js
import original from './original.mjs';
import {withAccountCleanup} from './account_cleanup.mjs';
import {withCloudSync} from './cloud_sync.mjs';
export default withCloudSync(withAccountCleanup(original));
```

4. Deploy with the existing Worker configuration. Verify an unauthenticated GET to /exo/config returns 403. Install the updated NOMO dev script and refresh the pet counter on reporting devices.
5. In Workspace V9.22, check the HTTPS Worker address in UID groups. Review the roles and gift lists. Select File 1 and optional shared templates. Update Egg List alone does not select the export template. Enter the publish secret next to Download exotic_master.zip and click Publish to Cloudflare. Review the destination and file names. Confirm the version appears.
6. In NOMO dev use 17 → 10. Select packages and press Enter for latest or type a retained version number. Review roles, recipients and package plans before installing. The existing installer requires local File 1 for team preservation, stops selected packages and leaves them stopped. Save the printed backup paths. Pulling an older version reapplies templates using current team data and chosen roles. It does not restore an exact device snapshot.

The Worker keeps the newest five versions, up to 1,400,000 base64 characters each. Publish and pull are manual. The normal offline ZIP option remains available.

Option 17 → 9 tracks first observation from account reads and confirmed gameplay from registry dates or successful Hatcher reports carrying a UID, job ID and state time. Updates use existing requests. Old counters without UIDs must be refreshed. Market accounts depend on registry activity fields. Missing history cannot be reconstructed. After 30 days without evidence, unreported rows join archive suggestions. Review them carefully because a device may simply be offline. A suggestion requires confirmation and can be restored. Ban status still comes from the registry.

## Pandora Hatcher
For existing EXO deployments, run cloud_sync.sql again on the same D1 database
(CREATE TABLE IF NOT EXISTS), then redeploy the Worker with the updated cloud_sync.mjs.
Keep the existing entry point, bindings and secrets. Do not deploy this module alone.
The new /pandora/config route retains five versions separately from EXO.

Open GAG_Workspace_V9_29.html on the PC. Use the EXO registry host and publishing
secret. Paste Copy Config v1 in Pandora Hatcher and click Publish Pandora.
Check shared values before publishing. Never paste a loader or premium key.
On Redfinger use 17 → 12, Enter for latest or type a version. Pandora must have
created its eight settings files for each configured username first. Select packages
and confirm. Packages stay stopped. Backups go in ~/.nomo/pandora-backups.
