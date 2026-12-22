# NOMO account cleanup

Use Option 17 → 9. Review the scope at the top of the list. S previews the starred suggestions, A archives numbered rows, P pauses for a number of hours and R restores. Enter cancels the preview. Nothing is deleted. Archived accounts stay in the registry for restoration.

The seven-day flag and 30-day archive suggestion use explicit Unix activity timestamps in seconds or milliseconds. Registration and update dates do not count. A Hatcher heartbeat must have a matching UID and a job ID. Unknown dates and bans without clear duration need review. Permanent bans and future ban end times appear as suggestions when supplied by the registry. NOMO does not query Roblox for ban history.

Without the adapter, exclusions apply on the device for that Worker URL. Use 17 → 7 after cleanup and import nomo_uid_groups.json in Workspace V9.17. Direct Worker reads cannot see device-only preferences. Applying groups removes excluded recipients and keeps other manual recipients unless receiver replacement is checked. Regenerate the ZIP after restoring an account or after a pause expires. Previously saved exports are snapshots. Existing Roblox permissions and running games are unchanged.

## Optional shared archive

For a module-style Worker with an existing authenticated /accounts handler, keep the original handler and its bindings. Add account_cleanup.mjs as a module. Bind CLEANUP_DB to D1, run account_cleanup.sql once and configure NOMO_CLEANUP_SECRET as a Worker secret matching the NOMO registry secret. Use only with trusted registry clients, as this secret authorizes cleanup writes. Do not put the value in source. Wrap the original default export in the entry module, for example with the original module saved as original.mjs.

```js
import original from './original.mjs';
import {withAccountCleanup} from './account_cleanup.mjs';
export default withAccountCleanup(original);
```

Test on staging first. The adapter adds a revision and exclusion map to authenticated account reads and checks the revision on POST /accounts/cleanup. It keeps the account list intact. Only updated clients apply the exclusions. Existing CORS rules must permit the browser's X-Nomo-Secret header for direct sync. Confirm the menu says shared Cloudflare before making shared changes. Device-only archives remain independent. Use L to manage those after deployment. Older clients should use a filtered export instead of live sync.
