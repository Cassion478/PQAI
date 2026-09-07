# PQAI Development Workflow

This document outlines the standard Git and development workflow for the PaperQuery AI (PQAI) project.

## 1. Branching Strategy

The `main` branch is the **stable, deployable foundation** of the project. Direct commits to `main` are restricted.

All new development must occur on isolated branches.

### Naming Conventions
When creating a new branch, use one of the following prefixes to clearly indicate its purpose:

*   `feature/` - New features or major structural additions (e.g., `feature/embedding-pipeline`)
*   `fix/` - Bug fixes or constraint corrections (e.g., `fix/duplicate-author-bug`)
*   `docs/` - Documentation updates (e.g., `docs/update-architecture`)
*   `refactor/` - Code restructuring without behavioral changes
*   `test/` - Adding or updating tests

## 2. The Pull Request (PR) Workflow

Follow these steps for any new work:

1.  **Sync Local Repository:**
    ```bash
    git checkout main
    git pull origin main
    ```

2.  **Create a Feature Branch:**
    ```bash
    git checkout -b feature/<descriptive-name>
    ```

3.  **Develop and Commit:**
    Make your changes, run local tests, and create meaningful, atomic commits.
    ```bash
    git add .
    git commit -m "<descriptive message>"
    ```

4.  **Push the Branch:**
    ```bash
    git push -u origin feature/<descriptive-name>
    ```

5.  **Open a Pull Request:**
    Navigate to the GitHub repository and open a Pull Request against `main`. Provide a clear title and a description explaining *what* changed and *why*.

6.  **Continuous Integration (CI):**
    GitHub Actions will automatically spin up the PostgreSQL infrastructure and run the test suite. **All CI checks must pass** before a PR can be merged.

7.  **Review and Merge:**
    Once approved and passing, merge the PR into `main`. The feature branch should be safely deleted after the merge.

## 3. Writing Tests
Any change to the core schema, evaluation logic, or retrieval pipeline should include corresponding tests under the `tests/` directory to ensure regressions are caught automatically by the CI pipeline.
