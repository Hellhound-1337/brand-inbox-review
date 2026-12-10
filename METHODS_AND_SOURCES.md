# M03 attended workbench: sources, design and limitations

- New `fixtures/forge-inbox.json`: 12 independently written fictional test messages. Every
  sender-style marker and contact point in it is fictional, including reserved example domains and
  a North American fictional 555 example. No private messages or customer dataset are shipped.
  The caller may load only material authorized for local processing.
- The original M03 intent lexicon functions as a redacted-content routing proposal.
  Added policy rules conservatively hold known security-sensitive and instruction-like cases.
  The queue gates are separate from the message and cannot execute it. Style changes,
  explicit review, expiry and approved-only export are implemented in Python standard library.
- No runtime LLM is connected or measured. [LM Studio protocol documentation](https://lmstudio.ai/docs/developer/)
  and [Pydantic](https://github.com/pydantic/pydantic) are reference candidates only; nothing
  is copied from or transmitted to either. No OAuth credentials, remote API or account access.
- Normalization and bounded pattern detection cover common email/link, marked-name, order
  and phone/payment-like inputs; no broad PII-recognition claims. Never display incoming body,
  sanitized excerpt, contact field, or source fingerprint in review or export. Route quality
  varies by phrasing; the demo does not give a blind accuracy, generalization, or tone score.
- Threat boundaries: loopback host validation, external Origin rejection, no external scripts,
  no logging of submitted bodies, no send endpoint. The review token and state are confidential
  to the local OS/browser session, not hardened against a compromised device. Assisted-tech
  testing, real operator data validation, licensing and any publication remain open.
