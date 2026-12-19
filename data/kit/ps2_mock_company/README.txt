CodeBharat 2026 | PS 2 Mock Company Kit (fictional data only)

Company: Meridian Components Pvt Ltd (fictional), 120 people, 7 departments.
Amounts are in INR. 'Today' in this world is early December 2026.

org/         company.json, employees.csv (who reports to whom, who is on leave, delegates),
             budgets_2026Q4.csv, vendors.csv (approved, blacklisted, pending)
policies/    P01-P10 as plain text: approval matrix, quotes, vendors, budget, splitting, SLAs,
             leave and delegation, separation of duties, human authorisation, records
requests/    inbox.json and inbox.txt: 31 email-style requests (use any, all, or write your own)
history/     past_cases.csv: 300 finished requests, one row per step, with when it became
             ready, when work started, and when it finished (use it to find where time is lost)
tools/       mock_tools.py (optional): fake email, PO and notify endpoints that only write a log

You may use this kit, extend it, or build your own mock data. You may not use real data.
Needs: Python 3 only. Everything works offline.
