# Apple Shared Album Backup

The domain for preserving Apple Shared Album content and presenting it locally.

## Language

**Shared Album**:
An Apple collection that contains media and associated conversation context.
_Avoid_: Album, gallery

**Snapshot**:
The complete state of a **Shared Album** at a backup run, including media, comments, reactions, and metadata.
_Avoid_: Export, copy

**Media**:
A photo or video preserved from a **Shared Album**.

**Comment**:
A message attached to a **Shared Album** or one of its **Media** items.
_Avoid_: Note, caption

**Reaction**:
An author-attributed response to a **Shared Album** or one of its **Media** items.

**Removal**:
A record that a remote **Media** item or **Comment** was absent in a later **Snapshot** and remains retained locally.

**Timeline**:
A chronological local view of **Media**, ordered by upload time and including its **Comment** and **Reaction** context.

**Export**:
A read-only copy of **Shared Album** **Media** and metadata produced by macOS Photos or an authorized export handoff.
_Avoid_: Download, import

**Conversation Sidecar**:
Optional user-supplied metadata describing **Comment** and **Reaction** records for an **Export** when osxphotos JSON sidecars are unavailable.
