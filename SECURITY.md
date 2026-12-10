# Security Policy

## Reporting Vulnerabilities

We take security vulnerabilities seriously. If you discover a security issue, please report it responsibly.

### How to Report

1. **Do NOT** create a public GitHub issue for security vulnerabilities
2. Email security reports to: [security contact placeholder - add your email]
3. Include as much detail as possible:
   - Description of the vulnerability
   - Steps to reproduce
   - Potential impact
   - Any suggested fixes (optional)

### Response Timeline

- **Acknowledgment**: Within 48 hours
- **Initial Assessment**: Within 7 days
- **Status Update**: Every 14 days until resolution
- **Public Disclosure**: After patch release (with coordination)

## Security Considerations

### This Project Is A Proof-of-Concept

⚠️ **Important**: This software is provided as a **proof-of-concept** for educational and development purposes. It is **NOT** production-ready and should NOT be used in live Aadhaar data processing without:

- Comprehensive security audit
- Implementation of additional safeguards
- Compliance with UIDAI guidelines
- Legal approval for handling Aadhaar data

### Known Limitations

1. **HSM Compatibility**: A mock HSM is used by default for the demo; SoftHSM2 via PKCS#11 is used when configured (`USE_MOCK_HSM=false`). Production use requires a hardware HSM review.
2. **Encryption**: In mock mode, encryption is a demo-only XOR/base64 scheme and provides no real confidentiality. In real (SoftHSM) mode, payloads are AES-GCM encrypted with an HSM-held key.
3. **No API Authentication**: Currently no authentication on endpoints
4. **No Rate Limiting**: Vulnerable to abuse without proper configuration

### Security Best Practices for Deployment

1. **Use Hardware HSM** (Thales, Utimco, etc.) for production
2. **Enable TLS/HTTPS** before deploying
3. **Implement API authentication** (OAuth2, API keys)
4. **Configure firewall** to restrict access
5. **Enable audit logging** for all operations
6. **Regular key rotation** procedures
7. **Network isolation** - run in private network/VPC

### Data Protection

- The business database stores only a reference key (`reference_key`) — never plaintext Aadhaar
- The vault encrypts the full payload (in memory in this POC) and applies field-level masking to sensitive fields
- Soft delete by reference key: masked reads and detokenization return 404 afterwards

### Dependency Security

This project uses the following key dependencies. Ensure you keep them updated:

- `fastapi` / `uvicorn` - API framework and server
- `pydantic` - Request/response schemas
- `httpx` - business-api → vault-api client
- `python-pkcs11` - HSM interface (optional; only imported in real-HSM mode, with mock fallback)

### License

This project is licensed under the MIT License - see LICENSE file for details.

---

**Disclaimer**: This software is provided "as is" without warranty of any kind. Use at your own risk.