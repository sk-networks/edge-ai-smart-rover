# Complete GitHub Guide: Create, Push, Access & Deploy

This step-by-step guide walks you through **everything** from creating your GitHub repository to pushing this project, accessing it on any computer or Raspberry Pi, sharing large model weights, and hosting the **AGRI VISION** dashboard live for free.

---

## Step 1: Create a New Repository on GitHub

1. Sign in to [https://github.com](https://github.com).
2. Click the **`+`** icon (top-right corner) → **New repository**.
3. Fill in the form:
   - **Repository name:** `edge-ai-smart-rover`
   - **Description:** `Autonomous 6WD Edge-AI Smart Rover for Variable-Rate Spraying & Crop Health Monitoring (YOLOv8 ONNX + Raspberry Pi 4B + AGRI VISION Dashboard)`
   - **Visibility:** Choose **Public** (best for portfolio/resume) or **Private**.
   - **IMPORTANT:** Leave **all** checkboxes **UNCHECKED**:
     - ❌ *Add a README file* (we already created a full one!)
     - ❌ *Add .gitignore* (we already created one!)
     - ❌ *Choose a license* (we already added MIT `LICENSE`!)
4. Click **Create repository**.
5. Copy the HTTPS URL shown on the screen, for example:
   ```text
   https://github.com/<YOUR_USERNAME>/edge-ai-smart-rover.git
   ```

---

## Step 2: Check Git Identity & `.gitignore` Locally

Open **PowerShell** inside the project folder and verify:

```powershell
git --version
git config --global user.name
git config --global user.email
```

If you want to update them:
```powershell
git config --global user.name "Your Full Name"
git config --global user.email "your-github-email@example.com"
```

### Verify `.gitignore` Is Protecting Secrets & Large Files

```powershell
git status
```

Confirm you **do NOT** see:
- `*.pptx` (the raw 37 MB presentation is safely excluded; optimized images are in `docs/images/`)
- `.env` or `config/google_credentials.json`
- `models/*.pt` or `models/*.onnx`
- `datasets/`, `logs/`, `.venv/`, `__pycache__/`

---

## Step 3: Commit & Push Your Project to GitHub

> Note: Your local Git repository is initialized on branch `main` (GitHub's default). If `git init` hasn't been run yet, run the first line too.

```powershell
git init -b main
git add .
git status
git commit -m "feat: initial release of Edge-AI Smart Rover codebase, docs, and dashboard"
git remote add origin https://github.com/<YOUR_USERNAME>/edge-ai-smart-rover.git
git push -u origin main
```

### Authentication When Pushing

GitHub no longer accepts your account password in the terminal. You have two options:

- **Option A — Browser Sign-In (Easiest on Windows):**  
  Git for Windows uses **Git Credential Manager**. On your first `git push`, a browser popup will ask you to sign in to GitHub and click **Authorize**. Done!
- **Option B — Personal Access Token (PAT):**  
  1. Go to GitHub → **Settings** → **Developer settings** → **Personal access tokens** → **Fine-grained tokens** (or **Tokens (classic)** with `repo` scope).
  2. Generate a token and copy it.
  3. Paste the token when Git asks for your password.

*(Never paste your token into code, README, or chat messages!)*

---

## Step 4: Push Future Updates (Daily Workflow)

Whenever you edit code, add photos, or update docs:

```powershell
git status
git add .
git commit -m "feat: describe your change clearly"
git push
```

Recommended commit prefixes (Conventional Commits):
- `feat:` — new feature
- `fix:` — bug fix
- `docs:` — README or documentation update
- `test:` — unit tests
- `refactor:` — code cleanup without behavior change

---

## Step 5: Access Your Repository Anywhere

### A. On the Web (Share with Faculty / Recruiters / Teammates)
```text
https://github.com/<YOUR_USERNAME>/edge-ai-smart-rover
```

### B. Clone on Another Laptop or Raspberry Pi
```bash
git clone https://github.com/<YOUR_USERNAME>/edge-ai-smart-rover.git
cd edge-ai-smart-rover
```

### C. Keep Your Local Copy Up to Date
```bash
git pull origin main
```

### D. Download Without Installing Git
Open your GitHub repository URL → click the green **`<> Code`** button → **Download ZIP**.

---

## Step 6: Share Large `.onnx` / `.pt` Model Weights via GitHub Releases

GitHub rejects individual files over **100 MB** and slows down with large binaries in Git history. Instead, upload trained weights as a **Release Asset**:

1. Open your GitHub repo → click **Releases** (right sidebar) → **Create a new release**.
2. Tag version: `v1.0.0`.
3. Title: `Edge-AI Smart Rover v1.0.0 — YOLOv8n Tomato Model`.
4. Drag & drop `best.onnx` (and optionally `best.pt`) into the **Attach binaries** box.
5. Click **Publish release**.
6. On the Raspberry Pi, download directly into `models/best.onnx`.

---

## Step 7: Host AGRI VISION Dashboard Live on GitHub Pages (Free!)

Your `dashboard/` folder is pure HTML/CSS/JS — zero build step needed!

1. Go to your GitHub repo → **Settings** → **Pages**.
2. Under **Build and deployment** → **Source**, choose **GitHub Actions** *or* copy `dashboard/` to a `docs/`/`gh-pages` branch, e.g.:
   - Quick CLI method (publishes `dashboard/` to `gh-pages` branch):
     ```bash
     git subtree push --prefix dashboard origin gh-pages
     ```
   - Then in **Settings → Pages → Branch**, select **`gh-pages`** and **`/ (root)`** → click **Save**.
3. Within ~60 seconds, your live dashboard will be online at:
   ```text
   https://<YOUR_USERNAME>.github.io/edge-ai-smart-rover/
   ```

---

## Step 8: Collaborate Safely Using Branches & Pull Requests

Never break `main` right before a demo or review!

```bash
git checkout -b feat/mosfet-pwm-pump
# ... edit files and test ...
pytest -v
git add .
git commit -m "feat: add MOSFET PWM duty cycle calibration"
git push -u origin feat/mosfet-pwm-pump
```

Then open GitHub → click **Compare & pull request** → verify the green **CI** checkmark passes → click **Merge pull request**.

---

## Troubleshooting Common Git Errors

| Error Message | Fix |
| --- | --- |
| `remote origin already exists` | `git remote set-url origin https://github.com/<YOUR_USERNAME>/edge-ai-smart-rover.git` |
| `failed to push some refs` | Remote has newer commits (e.g. you checked "Add README"). Run `git pull origin main --rebase` then `git push -u origin main`. |
| `GH001: Large files detected` | A file >100 MB was committed. Remove it with `git rm --cached <file>`, add it to `.gitignore`, amend commit, and push. |
| `Permission denied (publickey)` | Switch to HTTPS URL or configure SSH keys in GitHub Settings → SSH and GPG keys. |
| `fatal: not a git repository` | You're in the wrong folder. `cd` into the project root directory first. |
