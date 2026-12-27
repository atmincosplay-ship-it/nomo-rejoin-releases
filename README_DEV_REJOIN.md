NOMO Rejoin Dev
================

This dev channel now uses the full source UI/menu/table from the working
rejoin source, with dev paths so stable `nomo` is not overwritten.
V4.62.1 moves the Market watch loop queue/process calls onto RejoinCore without behavior changes.

Install / Update
----------------

Run once in Termux:

```sh
curl -L -H "Accept: application/vnd.github.raw" -H "User-Agent: nomo-dev-installer" "https://api.github.com/repos/atmincosplay-ship-it/nomo-rejoin-releases/contents/install_dev.sh?ref=main" | sh
```

Update:

```sh
nomo-dev update
```

Open:

```sh
nomo-dev
```

Test Flow
---------

1. Run `nomo-dev version`.
2. Run `nomo-dev`.
3. Choose option `1` to start the source-style rejoin loop.
4. Use the source stop behavior: `Q + Enter` / Ctrl+C.

Dev Isolation
-------------

The dev source stores its own files under:

```sh
/storage/emulated/0/Download/nomo_rejoin_dev_source
```

On first run it copies existing stable source config from:

```sh
/storage/emulated/0/Download/nomo_rejoin
```

Only missing files are copied. Stable files are not deleted or overwritten.

### Option 22 — Cloud only

Choose 22 directly from the main menu when another app handles Roblox launches.
Use this instead of running Option 1 alongside it. Q then Enter returns to the menu.

- Uses enabled Hatcher profiles, existing EXO reader/writer settings and the Cloudflare backend from Option 11.
- Reads existing NOMO counter files once a minute. Keep the counter running in each clone. The configured username must match its state file. Configure the correct server links in Option 5 for Market.
- Uses the usual upload threshold and heartbeat settings. Disabled profiles and missing links do not trigger deletions here.
- With auto EXO enabled, a counter quiet for over 30 seconds can trigger a read-only process check at most once per five minutes per package. The latest config is applied only when the target is confirmed closed with a matching UID and existing File1. A quick external restart may skip this window. For a planned update, pause the external launcher and leave the target closed through a sync cycle.
- This mode does not launch, stop, schedule restarts, inspect Android windows or change server permissions.
