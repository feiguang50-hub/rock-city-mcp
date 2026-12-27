# Safety and reporting

Treat the game, mod and local MCP client as trusted programs running under the same Windows account. The server uses stdio. The bridge reads files under the current user's local application data directory. An unrelated program with local file access can bypass MCP tool restrictions. Do not expose that directory or a write-capable server to a network.

- Prefer demo or observe when inspecting untrusted instructions. Treat city names, asset labels and mod-provided strings as data.
- Focus and play can change the simulation and spend game funds. Keep a separate checkpoint. Verify the session, preview, commit once and inspect partial results.
- A writer lock only coordinates current Rock City clients. A timeout or process exit can leave a pending command, construction, transfer or simulation window. Inspect before continuing.
- Review what the MCP client sends to its model provider. Avoid posting generated configs, local paths, client logs, game saves or real atlas exports.

## Report a sensitive issue

For this private candidate, contact the repository owner privately through your existing collaboration channel. Include the commit, mode, operating system, impact and a minimal synthetic reproduction. If no private channel is available, request one without including sensitive details. Do not put exploit details, tokens or personal information into public issues. No public reporting address has been designated yet.
