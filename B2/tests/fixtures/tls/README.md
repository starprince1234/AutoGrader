# 测试专用 TLS 证书

`server.crt` / `server.key` 是**只为测试**生成的自签证书（CN=localhost，SAN 含 127.0.0.1，有效期至 2036 年），
用于 `tests/test_imap_tls.py` 在进程内起一个真实的 IMAP over TLS 服务器：

- 私钥只用于本仓库的测试进程，**不得**用于任何部署或真实邮箱；
- 证书没有被任何系统信任库收录，测试通过 `B2_IMAP_SSL_CA_FILE` 显式信任它；
  这正是被测行为的一部分——证书与主机名校验默认开启，且没有"跳过校验"的开关。

需要重新生成时（本机装有 `cryptography`）：

```python
import datetime, ipaddress
from pathlib import Path
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
now = datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc)
cert = (
    x509.CertificateBuilder()
    .subject_name(name).issuer_name(name)
    .public_key(key.public_key())
    .serial_number(x509.random_serial_number())
    .not_valid_before(now).not_valid_after(now + datetime.timedelta(days=3650))
    .add_extension(x509.SubjectAlternativeName([
        x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
    ]), critical=False)
    .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
    .sign(key, hashes.SHA256())
)
Path("server.crt").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
Path("server.key").write_bytes(key.private_bytes(
    encoding=serialization.Encoding.PEM,
    format=serialization.PrivateFormat.TraditionalOpenSSL,
    encryption_algorithm=serialization.NoEncryption(),
))
```
