"""Loopback SMTP regression test; dummy credentials, no external delivery."""
import base64
import grp
import os
from pathlib import Path
import socket
import shutil
import ssl
import subprocess
import tempfile
import threading

with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    root.chmod(0o755)
    cert, key = root / 'cert.pem', root / 'key.pem'
    subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
                    '-keyout', str(key), '-out', str(cert), '-days', '1',
                    '-subj', '/CN=localhost', '-addext', 'subjectAltName=DNS:localhost'],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    cert.chmod(0o644)
    # The setgid executable must use the system trust store: OpenSSL may
    # intentionally ignore SSL_CERT_FILE for a privileged executable.
    shutil.copyfile(cert, '/etc/pki/ca-trust/source/anchors/dma-loopback-test.crt')
    subprocess.run(['update-ca-trust'], check=True)
    for mode in ('starttls', 'implicit-tls'):
        listener = socket.socket()
        listener.bind(('127.0.0.1', 0))
        listener.listen(1)
        listener.settimeout(35)
        port = listener.getsockname()[1]
        events, errors = [], []
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(str(cert), str(key))

        def serve():
            try:
                connection, _ = listener.accept()
                connection.settimeout(30)
                encrypted = mode == 'implicit-tls'
                if encrypted:
                    connection = context.wrap_socket(connection, server_side=True)
                stream = connection.makefile('rwb', buffering=0)
                stream.write(b'220 localhost test SMTP\r\n')
                authenticated = False
                while True:
                    command = stream.readline()
                    if not command:
                        break
                    verb = command.split(None, 1)[0].upper()
                    print(f'{mode}: received {verb.decode("ascii")}', flush=True)
                    if verb == b'EHLO':
                        stream.write(b'250-localhost\r\n' +
                                     (b'250-STARTTLS\r\n' if not encrypted else b'') +
                                     b'250 AUTH PLAIN\r\n')
                    elif verb == b'STARTTLS':
                        assert not encrypted
                        stream.write(b'220 Start TLS\r\n')
                        stream.close()
                        connection = context.wrap_socket(connection, server_side=True)
                        stream = connection.makefile('rwb', buffering=0)
                        encrypted = True
                    elif verb == b'AUTH':
                        assert encrypted, 'Authentication was not encrypted'
                        parts = command.strip().split()
                        assert parts[1] == b'PLAIN', parts[:2]
                        decoded = base64.b64decode(parts[2], validate=True)
                        assert decoded == b'\0test-user\0test-password', f'Dummy credentials mismatch: {decoded!r}'
                        authenticated = True
                        events.append('AUTH PLAIN over TLS')
                        stream.write(b'235 Authentication successful\r\n')
                    elif verb in (b'MAIL', b'RCPT'):
                        assert authenticated, f'{verb!r} before AUTH'
                        stream.write(b'250 OK\r\n')
                    elif verb == b'DATA':
                        assert authenticated, 'DATA before AUTH'
                        stream.write(b'354 End with dot\r\n')
                        while stream.readline() != b'.\r\n':
                            pass
                        events.append('message accepted by loopback fixture')
                        stream.write(b'250 Accepted\r\n')
                    elif verb == b'QUIT':
                        stream.write(b'221 Goodbye\r\n')
                        break
                    else:
                        raise AssertionError(f'Unexpected SMTP command: {verb!r}')
                stream.close()
                connection.close()
            except BaseException as error:
                errors.append(repr(error))
                print(f'{mode} fixture error: {error!r}', flush=True)
            finally:
                listener.close()

        spool = root / mode
        spool.mkdir()
        os.chown(spool, 0, grp.getgrnam('mail').gr_gid)
        spool.chmod(0o2775)
        Path('/etc/dma/dma.conf').write_text(
            f'SMARTHOST localhost\nPORT {port}\nSECURETRANSFER\nVERIFYCERT\nAUTHPATH /etc/dma/auth.conf\n'
            f'NULLCLIENT\nSPOOLDIR {spool}\n' +
            ('STARTTLS\n' if mode == 'starttls' else ''))
        Path('/etc/dma/auth.conf').write_text('test-user|localhost:test-password\n')
        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        environment = dict(os.environ, SSL_CERT_FILE=str(cert))
        result = subprocess.run(['/usr/sbin/dma', '-D', '-f', 'sender@example.invalid',
                                 'recipient@example.invalid'],
                                input='From: sender@example.invalid\nTo: recipient@example.invalid\n'
                                      'Subject: local AUTH PLAIN regression\n\nTest only.\n',
                                universal_newlines=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=45, env=environment)
        thread.join(timeout=5)
        assert not thread.is_alive(), 'SMTP fixture did not finish'
        assert not errors, errors
        assert result.returncode == 0, (result.returncode, result.stdout, result.stderr)
        assert len(events) == 2, events
        print(f'{mode}: AUTH_PLAIN_TLS_OK; certificate verification enabled; loopback only', flush=True)
