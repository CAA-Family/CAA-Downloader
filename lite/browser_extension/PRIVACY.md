# Privacy Policy: CAA Downloader Integration

The extension hands downloads over to the **CAA Downloader** application on the same computer.

**What it reads, and when**
- The address, file name and size of a download that the browser starts or that you send from the menu.
- The address of the page the download came from, and the cookies of the download's own site. The application needs both to fetch files that require you to be signed in.
- Addresses of videos on the open page, to offer them for download. They are kept in memory until the tab is closed.

**Where it goes**
- Only to the CAA Downloader application on this computer, through Native Messaging or `127.0.0.1`.
- Nothing is sent to the developers or to any other server. There are no analytics, no ads and no remote code.

**What it stores**
- Your settings (on/off, port, access key, exceptions, shortcut keys, paused sites) in the browser's local extension storage. Removing the extension deletes them.

## Why each permission is needed

| Permission | Reason |
| :--- | :--- |
| `downloads` | Notice a new download, cancel it in the browser and hand it to the application |
| `cookies` | Download files that are available only to signed-in users; read only for the site of the file |
| `contextMenus` | "Download with CAA Downloader" in the right-click menu |
| `storage` | Remember the settings listed above |
| `tabs` | Know the address of the current page for "Off on this site" and as the `Referer` |
| `webRequest` | Notice video streams on a page (observing only, nothing is blocked or changed) |
| `nativeMessaging` | Talk to the application and start it when it is closed |
| `<all_urls>` | A download can start on any site |
