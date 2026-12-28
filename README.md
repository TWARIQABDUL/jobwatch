# My Job Search

Checks the MIFOTRA job listings every 5 hours, for free, using GitHub.

## Setup
1. Make a free account at github.com.
2. Create a new **public** repository, for example `jobwatch`.
3. Unzip these files and upload them. The file `.github/workflows/check.yml` is in a hidden folder.
   If it does not upload, use **Add file > Create new file**, type `.github/workflows/check.yml`
   as the name, and paste its contents.
4. **Settings > Pages**: choose "Deploy from a branch", branch `main`, folder `/docs`, then Save.
5. **Settings > Actions > General > Workflow permissions**: choose "Read and write".
6. **Actions > Check jobs > Run workflow** to run the first check.

Your website: `https://YOUR-USERNAME.github.io/jobwatch/`

## Good to know
- New jobs create a GitHub "issue", which GitHub can email to you (check your notification settings).
- The site is public: anyone with the address can see it.
- GitHub may start scheduled runs a little late.
- If a run fails, open it and download `debug`. It shows what the reader received.
