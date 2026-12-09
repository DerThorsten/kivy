#!/bin/bash
# Build the emscripten-forge (browser) package of the local checkout:
#   scripts/build_emscripten_forge_pkg.sh [wasm32|wasm64] [rattler-build args]
# Output (a local conda channel): emscripten_forge/output
# $KIVY_WEB_CHANNEL: a local channel with packages that are not published yet
# (sdl3_image-static, ..., a rattler-build output dir of the recipes repo)
set -e

THIS_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"
REPO_ROOT=$(cd "$THIS_DIR/.." && pwd)
ARCH=${1:-wasm32}
shift || true

EMSCRIPTEN_FORGE_DIR=$REPO_ROOT/emscripten_forge
RECIPE_DIR="$EMSCRIPTEN_FORGE_DIR/recipe"
OUTPUT_DIR="$EMSCRIPTEN_FORGE_DIR/output"

# only the relevant parts of the repo are the source of the package
RECIPE_SRC_DIR="$EMSCRIPTEN_FORGE_DIR/recipe_src"
rm -rf "$RECIPE_SRC_DIR"
mkdir -p "$RECIPE_SRC_DIR"
cp -r "$REPO_ROOT/kivy" "$RECIPE_SRC_DIR/kivy"
cp "$REPO_ROOT/setup.py" "$REPO_ROOT/pyproject.toml" "$REPO_ROOT/MANIFEST.in" \
   "$REPO_ROOT/README.md" "$REPO_ROOT/LICENSE" "$REPO_ROOT/AUTHORS" "$RECIPE_SRC_DIR/"
# nothing of a native in-place build in the package
find "$RECIPE_SRC_DIR" \( -name "*.so" -o -name "__pycache__" \) -prune -exec rm -rf {} +
rm -f "$RECIPE_SRC_DIR/kivy/setupconfig.py" "$RECIPE_SRC_DIR/kivy/include/config.h" \
      "$RECIPE_SRC_DIR/kivy/include/config.pxi"

VERSION=$(cd "$REPO_ROOT" && python3 -c "exec(open('kivy/_version.py').read()); print(__version__)")
echo "kivy version: $VERSION"

sed -e "s|PATH_PLACEHOLDER_TO_BE_REPLACED|$RECIPE_SRC_DIR|g" \
    -e "s|VERSION_PLACEHOLDER_TO_BE_REPLACED|$VERSION|g" \
    "$RECIPE_DIR/recipe.yaml.template" > "$RECIPE_DIR/recipe.yaml"

# pinnings from the emscripten-6x branch of the recipes repo
VARIANT_FILE="$EMSCRIPTEN_FORGE_DIR/variant-6x.yaml"
if [ ! -f "$VARIANT_FILE" ]; then
    curl -o "$VARIANT_FILE" "https://raw.githubusercontent.com/emscripten-forge/recipes/refs/heads/emscripten-6x/variant.yaml"
fi

rattler-build build \
    --package-format tar-bz2 \
    ${KIVY_WEB_CHANNEL:+-c "$KIVY_WEB_CHANNEL"} \
    -c https://repo.prefix.dev/emscripten-forge/6x \
    -c microsoft \
    -c conda-forge \
    --target-platform "emscripten-$ARCH" \
    -m "$VARIANT_FILE" \
    --recipe "$RECIPE_DIR" \
    --output-dir "$OUTPUT_DIR" \
    "$@"
