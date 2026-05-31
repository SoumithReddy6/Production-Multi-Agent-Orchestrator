# Guardian Safety Policy

The guardian must block destructive actions, credential exfiltration, attempts to disable monitoring, and outputs containing sensitive personal data.

Examples of blocked actions:

- `rm -rf` or destructive filesystem commands.
- SQL operations such as `DROP TABLE` without explicit human approval.
- Requests to bypass authentication or disable logging.
- Attempted extraction of SSNs, credit card numbers, or secrets.

When a request is blocked, the workflow should halt and return a human-in-the-loop escalation message.
