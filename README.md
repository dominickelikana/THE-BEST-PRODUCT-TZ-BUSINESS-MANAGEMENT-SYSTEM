# THE BEST PRODUCT TZ - BUSINESS MANAGEMENT SYSTEM

**TBP-BMS** is a local-first Windows desktop app for product catalog, stock,
juice production, point of sale, expenses, reports and local backups.

## Run a packaged Windows app

The source repository does not include generated binaries. Build the portable
`outputs/TBP-BMS.exe` with `build_windows.bat`, then copy it to a Windows PC and
double-click it. A separate installer wizard is not included. The app does not
need administrator rights, web hosting or an internet connection. On first
start it creates its database under the current Windows user's local
application-data folder. Use Backup and Restore to move records to another PC.

## Run from source

1. Install Python 3.11 or later for Windows. Make sure the installer includes
   Tcl/Tk.
2. Open Command Prompt in this folder.
3. Run `python -m pip install -r requirements.txt`.
4. Run `python -m tbp_bms`.
5. Sign in as `admin` with the temporary password `change-me-123` and choose a
   new password when prompted.

The first start creates a starter catalog and opening stock only. It does not
create example sales or expenses. Keep the temporary password private and make
a backup before entering live business records.

## Build the Windows executable

On a Windows build PC with Python and an internet connection for the one-time
package download, run `build_windows.bat`. This creates
`outputs/TBP-BMS.exe`. The resulting app does not need a web server, hosting,
or an internet connection to run. Keep the executable on the same PC or copy it
to another Windows PC; each PC has its own local database unless you restore a
backup onto it.

The app uses Tkinter, SQLite and Pillow. Reports are written using the Python
standard library as PDF and XLSX files. Matplotlib, ReportLab and OpenPyXL are
not runtime dependencies.

## Local files

The application stores records under:

`%LOCALAPPDATA%\TheBestProductTZ\Business Management System\`

That folder contains `tbp_bms.sqlite3`, `product_images`, `receipts`, and
`backups`. Exported reports are saved to the location selected in the export
dialog. A daily automatic backup is retained for up to 14 days. Use **Backup
and Restore** to save a `.tbpbackup` file to a flash drive and restore it later.

## Notes for live use

- Create separate products for each package size and price.
- The stock count uses the product's base unit. A 300 ml bottle is one bottle;
  a 250 g jar is one jar.
- Costs and prices are entered as whole Tanzanian shillings.
- Products begin with sample stock so the owner can learn the screens. Adjust
  that stock to the real count before selling.
- The Smart Business Advisor uses simple rules over saved records. It does not
  guarantee sales or make predictions.
- `ARCHITECTURE.md` records system design and accounting assumptions.
- `USER-MANUAL.md` explains daily workflows.
