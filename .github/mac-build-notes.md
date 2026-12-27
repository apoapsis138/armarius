**Experimental, and untested by a person.** An automatic check opened it and started its host on one of GitHub's Macs, and nobody has used it on their own Mac yet. It may include changes that aren't in a full release. Keep a copy of any saga you care about.

**You need** a Mac with Apple silicon (an M1 or newer) and macOS 14.4 or later. Apple menu › **About This Mac** shows both. The automatic check ran on macOS 15, so macOS 14 is less certain. It doesn't run on an Intel Mac.

## Open it the first time

Armarius isn't signed with a paid Apple certificate, so macOS blocks it until you allow it.

1. Download **Armarius-macos-apple-silicon.zip** below, under **Assets**.
2. Open the zip in your Downloads folder, if your browser hasn't already, and drag **Armarius** into **Applications**.
3. Open **Armarius**. macOS says it wasn't opened. Click **Done**, not **Move to Trash**.
4. Open Apple menu › **System Settings** › **Privacy & Security**, and scroll down to **Security**.
5. Beside the line about Armarius, click **Open Anyway**. The button stays for about an hour after step 3.
6. Click **Open Anyway** again if macOS asks, and enter your Mac's password.

After that it opens like any other app.

## Good to know

- Your sagas are kept outside the app: in your Library folder, in `Application Support/Armarius`, unless you choose another. The **Sagas** page shows the folder in use.
- There are no sounds on a Mac.
- When the app says a new version is out, that version has no Mac download. Look for a newer Mac pre-release instead.
- If macOS asks whether Armarius may use your keychain when you host, that is where the host's key is kept.

## Tell us how it went

Please [open an issue](https://github.com/apoapsis138/armarius/issues/new) with your Mac's model and macOS version, and whether:

- it opened, and what macOS said if it didn't
- making a saga, saving it and opening it again worked
- the text and pictures look right
- hosting for players worked, if you tried it
