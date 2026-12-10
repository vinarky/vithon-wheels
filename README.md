# Vithon Android Wheels (`aarch64-linux-android`, Python 3.15)

Automated GitHub Actions builder for Android ARM64 (`cp315-cp315-android_24_arm64_v8a`) wheels that are not yet available on PyPI (such as `scipy`, `statsmodels`, `scikit-learn`, and Rust AI wheels like `safetensors` / `tokenizers`).

## Usage

Run the **Build Android Wheels** workflow manually from the **Actions** tab (`workflow_dispatch`), or push changes to `main`.
Built `.whl` files are uploaded as workflow artifacts and published to Releases / GitHub Pages (`/simple/`).
After a successful build or artifact publish, the PEP 503 index is regenerated from the release assets and published to the `gh-pages` branch.
