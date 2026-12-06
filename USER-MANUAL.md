# TBP-BMS user manual

## First sign-in

Start `TBP-BMS.exe` or run `python -m tbp_bms`. On first use, sign in with
username `admin` and temporary password `change-me-123`. Choose a new password
of at least 10 characters. The system stores a password hash locally.

The sample catalog starts with Passion Fruit Juice, Mango Juice, Natural
Honey, Simos, and Chia Seeds. Their sample opening quantities help demonstrate
the workflows. Confirm or adjust every count before trading. No sample sales,
expenses, or production batches are included.

## Daily workflows

### Products

Open **Products** and choose **Add product**. Enter a distinct SKU for each size
or package, select the product's base unit, and set cost, price, minimum stock,
supplier, and expiry behavior. Choose a JPG, JPEG, PNG or WEBP file to preview
and save a local product picture. Pictures are copied into the local app-data
folder. Use **Edit selected** to change product details. Use **Deactivate** to
remove a product from new sales while preserving its history.

### Inventory

Choose **Receive stock** when stock arrives. Record the quantity, unit cost,
expiry date if applicable, supplier, and source. Choose **Adjust / damage** for
stock counts, damaged goods, expiry write-offs or other corrections. Use a
positive or negative quantity change. **Movement history** shows the audit
trail. Sales and juice production also update stock automatically.

Stock status uses each product's minimum threshold: sufficient, low, or out of
stock. Batches with expiry dates are consumed in earliest-expiry order. The POS
will not sell expired batch quantities.

### Juice production

Open **Juice Production** and choose **Record production batch**. Select a
Homemade Juices product, record batch number, production date, quantity, unit
production cost, and expiry date. Finished stock is added at once. Ingredient
stock tracking is optional: enter one ingredient per line in the form
`SKU:quantity`, such as `MANGO-RAW:12`. The SKU must be an active product with
sufficient unexpired stock. Double-click a batch to inspect its ingredient
notes and stock use.

### Sales / POS

Select each product and quantity, then add it to the sale. The subtotal and
total due update automatically. Managers and administrators can enter an
authorized discount. Cashiers cannot apply discounts. Choose Cash, Mobile
money, Bank or Other and optionally select a customer. **Complete sale** records
the transaction and its cost snapshots, deducts stock, and saves a receipt
under the local `receipts` folder. The receipt can also be saved to another
location. A sale cannot overdraw stock or consume expired batches.

### Expenses and contacts

Record expenses from **Expenses** with date, category, amount, payment method
and optional supplier. Daily, weekly and monthly totals are shown above the
expense list. **Suppliers** and **Customers** store contact information for
receipts and stock records.

## Dashboard and reports

The dashboard shows recorded sales for today, this week and this month; total
revenue; estimated gross and net profit; expenses; stock alerts; expiry alerts;
recent transactions; and best-selling products. Charts update when you return
to the dashboard after recording a transaction.

**Business Analytics** compares calendar months, recorded expenses, categories
and current stock status. **Smart Business Advisor** displays simple rules
based on saved sales, stock and expiry dates. Recommendations are prompts for
review, not guarantees.

In **Reports**, choose a report type and date range, then preview it. Export to
PDF or XLSX. Date ranges apply to dated reports; the Inventory report displays
current on-hand quantities. Product category filters apply to product-related
reports.

## Users and permissions

- **Administrator**: all sections, including users, business settings and
  backup/restore.
- **Manager**: daily operations and reports; cannot manage users, change
  business settings or restore data.
- **Cashier**: dashboard, catalog view, POS and sales history. Cashiers cannot
  edit products, stock, prices, discounts, expenses, settings or users.

Administrators can create accounts under **User Management**. New accounts and
password resets must be changed at the next sign-in.

## Business settings

Administrators can set the company name, phone, email, address, currency,
receipt footer, expiry alert window, logo and accent colour. The four starter
categories can be renamed or deactivated, and additional categories can be
created. A category with active products cannot be deactivated until those
products are moved or deactivated. The sidebar logo refreshes the next time the
app starts.

## Backup and restore

Open **Backup and Restore** and choose **Create a backup**. Save the
`.tbpbackup` file to another drive, including a USB flash drive. The archive
contains the SQLite database and product pictures. Automatic daily backups are
refreshed when the app closes and kept locally for up to 14 days.

To restore, choose a `.tbpbackup` file. Restoring replaces the current
database contents with the selected snapshot. Back up current records first if
they must be preserved. **Check database integrity** verifies SQLite and
checks that product stock totals agree with remaining stock lots.

## Data location and offline use

All transactions, pictures, reports and backups stay on the selected PC or
local drive. The app does not use an online account or cloud server. The
database folder is `%LOCALAPPDATA%\TheBestProductTZ\Business Management
System\`. Copy a backup to move records to a different computer.

## Profit calculation

Sale revenue includes the saved sale discount. Cost of goods sold uses the
recorded unit costs of stock lots consumed by the sale. Gross profit is net
sales less that cost. Estimated net profit subtracts entered operating
expenses. Missing or incorrect cost and expense records change the estimate;
this is not a tax filing or formal accounting system.
