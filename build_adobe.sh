# bash build_adobe.sh PREFIX MICROMAMBA. Builds the glTF part of Adobe's USD-Fileformat-plugins (Apache 2.0) on Linux.
# Leaves PREFIX/usd (OpenUSD 25.11 with Python, from conda-forge) and PREFIX/plugins. About two minutes and 3 GB.
set -e; P=$(realpath -m "$1"); M=$2; mkdir -p "$P"
"$M" create -y -q -r "$P/mamba" -p "$P/usd" --override-channels -c conda-forge "openusd=25.11=py313*" openimageio cxx-compiler cmake ninja draco zlib libboost-devel
git clone -q https://github.com/adobe/USD-Fileformat-plugins "$P/src"; git -C "$P/src" checkout -q 58ef4833db8390cd7cf8beba41a4a22cd2a16103
export CONDA_PREFIX="$P/usd" PATH="$P/usd/bin:$PATH"; set +e; for f in "$P"/usd/etc/conda/activate.d/*.sh; do . "$f"; done; set -e
cmake -S "$P/src" -B "$P/build" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_PREFIX_PATH="$P/usd" -Dpxr_ROOT="$P/usd" -DPython3_ROOT_DIR="$P/usd" -DCMAKE_INSTALL_PREFIX="$P/plugins" -DUSD_FILEFORMATS_ENABLE_{FBX,OBJ,PLY,SPZ,STL}=OFF -DUSD_FILEFORMATS_BUILD_TESTS=OFF -DUSD_FILEFORMATS_ENABLE_CXX11_ABI=ON
cmake --build "$P/build"; cmake --install "$P/build"
