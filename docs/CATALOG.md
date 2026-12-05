# Game catalog synchronization

## What is exported

The mod reads the live game and posts a JSON document:

| Section | Source | Stable id |
|---|---|---|
| `tools` | `Il2CppGasSim.Tool` enum (fallback: the 12 verified values) | `tool.<slug>` |
| `materials` | `SimDefaults.Walls()` (`WallDef`) | `material.<slug>` |
| `gases` | `SimDefaults.Species()` (`SpeciesDef`) | `gas.<slug>` |
| `reactions` | `SimDefaults.Reactions()` (`ReactionDef`) | `reaction.<slug>` |
| `components` | audited part types and their properties | `component.<slug>` |
| `metrics` | `EngineProbe` properties | `metric.<slug>` |

Every entry contains `id`, `name`, `category`, `type`, optional `index`,
`properties` and free-form `extra`. `index` is included for debugging only;
**rules are written with names**, never indices.

Top-level metadata: `game_version` (`Application.version`), `unity_version`,
`game_hash` (SHA-256 of `GameAssembly.dll`), `exported_at`.

### Slug rule

Lowercase, letters/digits kept, any other run collapsed to `.`, e.g.
`OneWayGate` → `onewaygate`. If the game ever renames a display string, the id
changes and the diff reports it.

## Backend behaviour

1. Entries are normalised (sorted by id) and serialised canonically.
2. SHA-256 → `content_hash`.
3. If the hash exists, nothing is stored; the response says `created: false`.
4. Otherwise a `catalog_versions` row is inserted and the diff against the
   previous version is computed:
   - `added`: ids present now, absent before;
   - `removed`: ids gone;
   - `changed`: same id, different properties.
5. The console shows the latest version, a change banner and a readable diff.

The catalog is a **snapshot**, not a live feed. If a game patch changes the
catalog, the next launch/upload creates a new version and flags it.

## What is data-driven in the game (audit findings)

- **Sandbox only**: `Content/chemicals.csv`, `reactions.csv`, `physics.csv` in
  `%USERPROFILE%\AppData\LocalLow\DefaultCompany\EngineSimulator\Content`.
  Missions, tutorials, challenges, Labrek and the level editor always run the
  built-in chemistry.
- **Wall materials and part types are hard-coded** in the game assembly. There
  is no registry that a mod could extend, so the catalog is read-only.
- The built-in challenge files are `.mission` v13 binaries under
  `EngineSimulator_Data\StreamingAssets\Challenges`; this project does not use
  that format.

## Admin console consumption

- `GAME CATALOG` shows versions, metadata and diffs.
- The console imports a `catalog.json` via the file picker if the game is not
  available.
- Creator tables are populated from `tools` + `components`, `materials` and
  `gases`; the metrics list comes from `metrics`.

## Known limitations

- The property schemas of parts are maintained in
  `game-mod/Telemetry/CatalogBuilder.cs` from the audited metadata. If the game
  adds a property, it will not appear until the mod is updated.
- The game hash changes on every patch, even when the catalog is identical; the
  hash is separate from the content hash, so identical content still dedupes.
- A malicious player can upload a catalog version (the mod needs that right).
  Size/count limits and deduplication apply; administrators should treat a
  catalog change as a signal, not as proof.
