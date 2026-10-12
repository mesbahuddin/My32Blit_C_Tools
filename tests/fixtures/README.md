# Baseline format fixtures

`formats.json` contains hand-specified small RW/PK/RL sprites, a two-glyph FONT blob, and a legacy RELO + 28-byte BLIT header. The sprites have two RGBA palette entries and 16 pixels (eight zeroes followed by eight ones); packed bytes are specified independently of the production encoder. The legacy package is a parser fixture only, not an executable game.

`two_layers.tmx` has layers intentionally out of order, one empty tile, and one horizontally flipped tile. Expected MTMX bytes are asserted independently in the test. These fixtures require no downloads or game assets.

Generated ARM artifacts from the verification command supply real application/package relocation and linker-layout checks. All paths are resolved from the checkout or verification environment variables, never a developer's absolute workspace path.
