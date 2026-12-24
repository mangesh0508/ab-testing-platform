# 4. The online version

The app can run on two free services: [Render](https://render.com) runs the program and [Neon](https://neon.com) keeps the PostgreSQL database. `render.yaml` holds the settings.

## What is different online
**One service instead of two.** On your computer the shop and the API are separate programs. The free plan gives one small server, so `src/web.py` runs both: the app at `/`, the shop at `/shop`. They call each other directly instead of over the network. The pages, the statistics and the database are the same.

**Limits, because anyone can use it** (`AB_ONLINE=1` switches them on):
| Limit | Why |
|---|---|
| Accounts and their tests are deleted after 7 days, when someone signs up or the server starts | keeps little about people, and saves space |
| 30 new accounts an hour, 500 in all | stops a program from filling the database |
| 5 tests per account, 7,000 planned visitors per version | the server has a tenth of a processor |
| 2 simulations at once, 1 million simulated visitors stored | the same, and the database is small |
| Requests over 100 kB are refused | protects the 512 MB of memory |
| 2 password checks at once, with a lighter Argon2 setting that OWASP recommends | each check needs memory |

The sign-up limit counts everyone together, not each address. Someone could therefore use it up and block new accounts for an hour. The real tests and the examples stay open to everybody.

## Put it online
1. In Neon, create a project in **AWS Asia Pacific (Singapore)**, the same region as the app, and copy its connection string.
2. In Render, choose **New > Blueprint** and this repository. Paste the connection string when it asks for `DATABASE_URL`. It contains a password, so never put it in a file or a message.
3. Select **Apply**. The first build also downloads the Upworthy archive and loads it into the database, so it takes several minutes. Later builds skip that.

## Limits of the free plans
- The app sleeps after 15 minutes without visitors, and the next visitor waits about a minute.
- If the server restarts during a simulation, it stops. Select **Send more visitors** to go on.
- There are no backups. The archive can be loaded again at any time; accounts are temporary anyway.
