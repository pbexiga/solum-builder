# Updating

## Knowing when a new version is out

The first time you open the app it asks once: **Check GitHub once a day for a newer Solum Builder?** Nothing goes online before you answer. If you say **Yes**, once a day the app asks GitHub for its newest release. That request carries nothing about you or your circuits, only the app's name and version. When a newer version is out, a line shows at the bottom right:

*Solum Builder 1.8.0 is out. What's new ↗ · How to update…*

**What's new ↗** opens the release's page on GitHub. **How to update…** shows the version you have and the commands for the way you run the app (Docker and Podman, or from source). In the Mac app it's **Update…**, which installs the new version and restarts. **×** hides the line until the next version comes out.

To change your answer, use **Check once a day for a newer Solum Builder** in File → **Settings…** ([Settings](settings.md#updates)). Help → **About Solum Builder** has a **Check for updates** button, which checks once even with the setting off. If the app can't reach GitHub, the daily check says nothing and tries again the next day. The About button says *Up to date*, or what went wrong, or that a new version is out with its **What's new ↗**. Then the button becomes **Update…** (**How to update…** outside the Mac app), the same as the line's, and opens its steps; About shows it straight away when the daily check has already found the version. The update's window shows the new version's *What's new* above the steps, with **What's new ↗** for the whole release page.

A build you made yourself (`docker compose up --build`, `make mac-app`) doesn't check: only a release build knows which releases are its own. Run from a clone, the app checks the GitHub repository you cloned from, so a fork's clone checks the fork.

## With Docker or Podman

In the folder with `compose.yaml`:

    docker compose pull && docker compose up -d

or with Podman:

    podman compose pull && podman compose up -d

Your circuits are in the data folder on your machine, not in the container, so nothing is lost. If the page looks wrong straight after an update, reload it once with Ctrl+Shift+R. To stay on one version, see the README's *Stay on one version*.

## From source

In the folder you cloned:

    git pull

Then, in its virtual environment, bring the packages up to date and start it again:

    pip install -c requirements.txt -e .
    solum serve

If you built the image from the clone, run `git pull`, then `docker compose up -d --build`.

## The Mac app

See [The Mac app](mac-app.md#updating).
