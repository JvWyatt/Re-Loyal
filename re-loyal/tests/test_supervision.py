"""CLI oficial en puerto efímero y DB vacía temporal; nunca el servidor habitual."""
import json
import os
from pathlib import Path
import re
import select
import signal
import socket
import subprocess
import sys
import time
from urllib.request import urlopen

import pytest

from repositories.migrations import CURRENT_VERSION


def wait_output(process, path, phrase, timeout=15):
    # El fichero evita bloqueos por pipes llenos y conserva el diagnóstico aislado.
    deadline = time.monotonic()+timeout
    while time.monotonic() < deadline:
        output = path.read_text()
        if phrase in output:
            return output
        if process.poll() is not None:
            raise AssertionError(output)
        time.sleep(.05)
    raise AssertionError('Timeout: '+path.read_text())


def test_official_startup_duplicate_shutdown_and_worker_failure(tmp_path, real_config):
    from repositories.migrations import migrate
    path = tmp_path/'isolated.sqlite3'
    migrate(path)  # Vacía: ningún trabajo ni adopción; ninguna API remota.
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port = sock.getsockname()[1]
    env = dict(os.environ, APP_ENV='development', PLATFORM_DATABASE=str(path), PORT=str(port),
               SECRET_KEY='isolated-supervisor-test-only-stable-key', PUBLIC_BASE_URL='',
               PUBLIC_ASSET_BASE_URL='', GOOGLE_WALLET_MODE='demo', LOYALTY_TEST_TOOLS='0',
               GOOGLE_WALLET_ISSUER_ID=real_config.issuer,
               GOOGLE_WALLET_SERVICE_ACCOUNT_FILE=str(real_config.credentials_file),
               GOOGLE_WALLET_CLASS_SUFFIX='isolated-test',
               GOOGLE_WALLET_ORIGINS=f'http://127.0.0.1:{port}', PYTHONDONTWRITEBYTECODE='1')
    root = Path(__file__).resolve().parents[1]
    output_path = tmp_path/'startup.log'
    cases = ['shutdown', 'worker_failure']
    if hasattr(os, 'pidfd_open'):
        cases.append('parent_failure')
    for case in cases:
        with output_path.open('w') as output:
            process = subprocess.Popen([sys.executable,'-B','app.py'], cwd=root, env=env,
                                       stdout=output, stderr=subprocess.STDOUT)
            worker_pid = None
            try:
                text = wait_output(process, output_path, 'Detener: Ctrl+C')
                worker_pid = int(re.search(r'Worker Wallet: PID (\d+)', text)[1])
                assert str(path) in text and 'development' in text and 'REAL' in text
                with urlopen(f'http://127.0.0.1:{port}/healthz', timeout=3) as response:
                    health = json.load(response)
                    assert response.headers['X-RELOYAL-Build'] == health['build']
                assert health['schema'] == CURRENT_VERSION and health['jobs'] == {}
                duplicate = subprocess.run([sys.executable,'-B','app.py'], cwd=root, env=env,
                                           capture_output=True, text=True, timeout=15)
                assert duplicate.returncode == 1 and 'Ya hay un proceso' in duplicate.stdout
                duplicate = subprocess.run([sys.executable,'-B','app.py','--worker'], cwd=root, env=env,
                                           capture_output=True, text=True, timeout=15)
                assert duplicate.returncode == 1 and 'Ya hay un proceso' in duplicate.stdout
                if case == 'parent_failure':
                    descriptor = os.pidfd_open(worker_pid)
                    try:
                        process.kill()  # Solo el padre aislado creado por esta prueba.
                        assert process.wait(timeout=10) == -signal.SIGKILL
                        assert select.select([descriptor], [], [], 10)[0], 'El worker huérfano no terminó'
                    finally:
                        os.close(descriptor)
                elif case == 'worker_failure':
                    os.kill(worker_pid, signal.SIGTERM)  # Solo el hijo aislado creado por esta prueba.
                    assert process.wait(timeout=10) == 1
                    assert 'worker terminó inesperadamente' in output_path.read_text()
                else:
                    process.send_signal(signal.SIGTERM)
                    assert process.wait(timeout=15) == 0
                if case != 'parent_failure':
                    with pytest.raises(ProcessLookupError):
                        os.kill(worker_pid, 0)
            finally:
                if process.poll() is None:
                    process.terminate()
                    process.wait(timeout=45)
