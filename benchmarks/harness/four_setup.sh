#!/bin/bash
# Run inside the networked setup container only, with an empty volume at /opt/arms.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq tmux curl xz-utils ripgrep
cd /opt/arms
mkdir node dsh bin lib
cp /usr/bin/{tmux,rg} bin
ldd /usr/bin/{tmux,rg} | awk '/=> \// {print $3}' | grep -vE '/(libc|libm|libpthread|libdl)\.so' | xargs -I{} cp -L '{}' lib/
curl -fsSL https://nodejs.org/dist/v24.11.1/node-v24.11.1-linux-arm64.tar.xz | tar -xJ --strip-components=1 -C node
export PATH=/opt/arms/node/bin:$PATH
npm install --prefix dsh --ignore-scripts --no-audit --no-fund @deepseek-ai/dsh@0.2.2-rc.1 @deepseek-ai/dsh-base@0.2.2-rc.1 @deepseek-ai/dsh-headless@0.2.2-rc.1 &
npm_pid=$!
curl -fsSL https://github.com/astral-sh/uv/releases/download/0.14.0/uv-aarch64-unknown-linux-gnu.tar.gz | tar -xz --strip-components=1 -C bin
export UV_PYTHON_INSTALL_DIR=/opt/arms/python UV_NATIVE_TLS=true
bin/uv venv --python 3.12.16 /opt/arms/venv
bin/uv pip install --python venv/bin/python openhands-sdk==1.62.0 openhands-tools==1.62.0 litellm==1.105.7
wait "$npm_pid"
