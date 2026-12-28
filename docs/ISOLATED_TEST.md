# Isolated order and refund test

Run only in a dedicated temporary Frappe v16 environment. The script submits synthetic stock, sales and financial documents and simulates confirmation of a generated PDF. Do not use a copy of business data.

- Use a private working directory with a separate MariaDB instance on `m.sock` and Redis on `r.sock`, both local Unix sockets with network listeners disabled.
- In its own sites directory use `test-c360.local`, database `c360test`, and the absolute private database socket. Set redis_cache, redis_queue and redis_socketio to the private Redis Unix URI. Enable allow_tests, pause_scheduler and mute_emails.
- Install Frappe, ERPNext and commerce_studio_360. Create only Example Trading (EXT), United Kingdom, GBP, Standard chart of accounts, Distribution domain, Demo Bank and a fiscal year covering today. The test expects the standard customer, territory, warehouse and price list fixtures.
- From that isolated sites directory set COMMERCE_TEST_ROOT to its parent directory. Run the bench Python interpreter with the absolute path to tests/isolated_flow.py. Keep Python assertions enabled.
- Check that the output reaches Complete, refund complete and credit and refund linked. The script rolls back the database transaction. Dispose of the temporary services and files after the test.

The fixture receives 5 units, sells 2 for £40, collects £40 and refunds 1 for £20. The ending quantity must be 4, and the submitted invoice and credit note must both have zero outstanding. Physical printing, carrier communication and external payment transfers are outside this test.

A separate savepoint tests a £40 invoice with £3 commission and £1 shipping. It checks the unsaved receipt, duplicate protection, £36 bank debit, £4 expense debit, £40 receivable credit, £16 contribution and linked bank reconciliation. A second reconciliation must fail. The test rolls back this branch before exercising the original full payment and return.

Set COMMERCE_BENCHMARK=1 to stage 100 synthetic orders and measure the register query before the main test. The fixture rolls this branch back to a savepoint. The test also checks scheduler registrations, Guest permissions, a single courier handover and a gross profit of £20 on £40 net sales. These figures are synthetic and do not measure concurrent production throughput.
