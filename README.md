# Rajey Modern

Minecraft 1.21.1 · NeoForge 21.1.268 · Create, tech & automation, airships, RPG and magic.

## Join (first time, about 10 minutes)

1. Install **Prism Launcher**: https://prismlauncher.org/download and sign in with your Microsoft account.
2. Download **Rajey-Modern-Prism.zip** from the [latest release](https://github.com/RajeyWajey/rajey-modern-pack/releases/latest).
3. In Prism: **Add Instance → Import → Browse**, pick the zip, click OK.
4. Launch it. A window downloads all the mods (about 800 MB the first time), then the game starts.
5. Multiplayer → Add Server → the address you were sent.

If Prism says the Java version is wrong, click **Download Java** (or Settings → Java → Auto-detect / Download) and pick Java 21.

It uses up to 10 GB of RAM (already set; lower it to 8 GB in the instance settings on a 16 GB PC). After that, every launch checks for updates automatically,
so you never have to download anything again by hand.

## For the pack owner: changing mods

Run these in this folder, then commit and push. Friends get the change next launch; the server on its next restart.

```
python packtool.py add <modrinth-slug>            # add a mod (both sides)
python packtool.py add <modrinth-slug> --client   # client-only mod (e.g. visual/HUD mods)
python packtool.py update                         # update every mod to its newest 1.21.1 NeoForge version
python packtool.py remove <slug>                  # remove a mod
python packtool.py refresh                        # after editing config files by hand
```
