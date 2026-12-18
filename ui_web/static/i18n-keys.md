# New i18n keys of the web UI

Add these to `lang/en.json` and `lang/de.json`. The page works without them (English fallback, built into `js/strings.js`).

| key | English | German |
|---|---|---|
| `shell_devices` | Devices | Geräte |
| `shell_home` | Home | Startseite |
| `shell_settings` | Settings | Einstellungen |
| `shell_minimize` | Minimize | Minimieren |
| `shell_maximize` | Maximize | Maximieren |
| `shell_close` | Close | Schließen |
| `shell_settings_later` | More settings arrive in a later step. | Weitere Einstellungen folgen in einem späteren Schritt. |
| `shell_device_later` | This device's screen is not part of the new interface yet. | Die Seite dieses Geräts ist in der neuen Oberfläche noch nicht enthalten. |
| `ui_error` | Error: {err} | Fehler: {err} |
| `home_type_keypad` | Key pad | Tastenfeld |
| `home_type_mouse` | Mouse | Maus |
| `home_type_keyboard` | Keyboard | Tastatur |
| `home_not_connected` | not connected | nicht verbunden |
| `home_customize` | Customize | Individualisieren |
| `home_help_eyebrow` | Need help? | Hilfe benötigt? |
| `home_help_title` | Questions & bugs on GitHub | Fragen & Fehler auf GitHub |
| `home_plugins_eyebrow` | More from your devices | Mehr aus deinen Geräten |
| `home_plugins_title` | Discover plugins | Plugins entdecken |
| `home_plugins_btn` | Plugins | Plugins |
| `home_kofi_title` | Support the project on Ko-fi (footer icon) | Unterstütze das Projekt auf Ko-fi |
| `home_version` | Version {ver} | Version {ver} |
| `dp_rail_keys` | Key binding | Tastenbelegung |
| `dp_rail_settings` | Settings | Einstellungen |
| `dp_pages_title` | Pages | Seiten |
| `dp_on_pad` | On pad | Auf dem Pad |
| `dp_page_summary` | {keys} keys · {n} assigned | {keys} Tasten · {n} belegt |
| `dp_switch_to_page` | Show "{name}" on the pad | "{name}" auf dem Pad anzeigen |
| `dp_discard_title` | Unsaved changes | Ungespeicherte Änderungen |
| `dp_discard_msg` | The key has changes that were not applied. Discard them? | Die Taste hat Änderungen, die nicht übernommen wurden. Verwerfen? |
| `dp_discard_btn` | Discard | Verwerfen |
| `dp_key_n` | Key {n} | Taste {n} |
| `dp_key_empty` | empty | leer |
| `dp_grid_label` | DisplayPad keys | DisplayPad-Tasten |
| `dp_legend_default` | Default | Standard |
| `dp_legend_selected` | Selected | Ausgewählt |
| `dp_legend_assigned` | Assigned | Belegt |
| `dp_plugins_group` | Plugins | Plugins |
| `dp_key_select` | Select a key to edit its binding. | Wähle eine Taste, um ihre Belegung zu bearbeiten. |
| `dp_inspector_title` | Binding | Bindung |
| `dp_key_title` | Key {n} · Binding | Taste {n} · Bindung |
| `dp_clear_key` | Clear key | Taste leeren |
| `dp_apply` | Apply | Übernehmen |
| `dp_rotation_label` | Rotation | Drehung |
| `dp_debounce_help` | Ignore repeated presses within this time. | Wiederholte Tastendrücke innerhalb dieser Zeit ignorieren. |
| `dp_min_ms_help` | Shortest time per animation frame, in milliseconds. | Kürzeste Zeit pro Animationsbild in Millisekunden. |
| `settings_saved` | Saved | Gespeichert |
| `settings_remember_window` | Remember the window size | Fenstergröße merken |
| `settings_remember_window_hint` | Off: the window opens at 1280 × 720 every time, as in Mountain's Base Camp. | Aus: das Fenster öffnet jedes Mal mit 1280 × 720, wie im Base Camp von Mountain. |
| `settings_animations` | Animations on keys | Animationen auf Tasten |
| `settings_animations_hint` | Moving pictures that Alpenglow draws itself, such as the weather symbols, stay still when this is off. Your own GIFs are not affected. | Bewegte Bilder, die Alpenglow selbst zeichnet, etwa die Wettersymbole, stehen still, wenn das aus ist. Eigene GIFs bleiben unberührt. |
| `set_rail_general` | General | Allgemein |
| `set_macro_discard_msg` | This macro has changes that were not saved. Discard them? | Dieses Makro hat ungespeicherte Änderungen. Verwerfen? |
| `set_macro_delete_confirm` | Delete macro "{name}"? Keys that use it will do nothing. | Makro "{name}" löschen? Tasten, die es nutzen, tun dann nichts. |
| `set_macro_import_err` | Not a macro file: {err} | Keine Makro-Datei: {err} |
| `set_macro_imported` | Macro imported | Makro importiert |
| `set_macro_exported` | Saved to {path} | Gespeichert in {path} |
| `set_macro_already_running` | This macro is already running | Dieses Makro läuft bereits |
| `set_macro_running` | running | läuft |
| `set_macro_summary` | Steps: {n} · {mode} | Schritte: {n} · {mode} |
| `set_macro_pick` | Pick a macro on the left, or create a new one. | Wähle links ein Makro oder lege ein neues an. |
| `set_macro_run` | Run | Ausführen |
| `set_macro_no_steps` | No steps yet. Add one below. | Noch keine Schritte. Füge unten einen hinzu. |
| `set_macro_wait_after` | Wait after this step (ms) | Warten nach diesem Schritt (ms) |
| `set_macro_delay_own` | A delay step waits by its own value | Ein Warte-Schritt wartet so lange, wie sein Wert sagt |
| `set_macro_up` | Move up | Nach oben |
| `set_macro_down` | Move down | Nach unten |
| `set_macro_remove` | Remove step | Schritt entfernen |
| `set_macro_steps_help` | Steps run from top to bottom. Each key step holds one key: use Key Down and Key Up around other steps for combinations. Rec names the next key you press on this page. | Die Schritte laufen von oben nach unten. Jeder Tasten-Schritt hat eine Taste: für Kombinationen Taste drücken und Taste loslassen um andere Schritte setzen. Rec übernimmt die nächste Taste, die du auf dieser Seite drückst. |
| `set_macro_rec_key_title` | Record the next key you press | Nächste gedrückte Taste aufnehmen |
| `set_macro_press_key` | Press a key… | Taste drücken… |
| `set_macro_key_unknown` | That key has no name in macros. Pick one from the list. | Diese Taste hat in Makros keinen Namen. Wähle eine aus der Liste. |
| `set_macro_path_note` | Recorded mouse path ({file}), made in the classic interface | Aufgezeichneter Mausweg ({file}), in der klassischen Oberfläche erstellt |
| `set_macro_btn_left` | Left | Links |
| `set_macro_btn_middle` | Middle | Mitte |
| `set_macro_btn_right` | Right | Rechts |
| `set_macro_btn_back` | Back | Zurück |
| `set_macro_btn_forward` | Forward | Vor |
| `set_macro_scroll_up` | Up | Hoch |
| `set_macro_scroll_down` | Down | Runter |
| `macro_step_key_tap` | Key Tap | Taste tippen |
| `macro_step_key_down` | Key Down | Taste drücken |
| `macro_step_key_up` | Key Up | Taste loslassen |
| `macro_step_text` | Type Text | Text tippen |
| `macro_step_delay` | Delay (ms) | Warten (ms) |
| `macro_step_mouse_click` | Mouse Click | Mausklick |
| `macro_step_mouse_move` | Mouse Move | Maus bewegen |
| `macro_step_mouse_scroll` | Mouse Scroll | Mausrad |
| `macro_step_mouse_path` | Mouse Path | Mausweg |
| `macro_step_shell` | Shell | Shell |
| `macro_step_url` | Open URL | URL öffnen |
| `macro_step_folder` | Open Folder | Ordner öffnen |
| `macro_step_http` | HTTP request | HTTP-Anfrage |
| `macro_step_mqtt` | MQTT message | MQTT-Nachricht |
| `macro_step_profile` | Switch profile | Profil wechseln |
| `macro_net_wait` | Wait for the answer | Auf die Antwort warten |
| `macro_net_help` | The request goes out on its own, so the macro goes on at once. Tick the box to wait for the answer (at most 5 seconds). A failure does not stop the macro. Headers and the MQTT password are secret: a phone sees them as <hidden>, and an exported macro file has them empty. | Die Anfrage läuft für sich, das Makro macht sofort weiter. Mit dem Haken wartet es auf die Antwort (höchstens 5 Sekunden). Ein Fehler hält das Makro nicht an. Header und das MQTT-Passwort sind geheim: Ein Handy sieht sie als <hidden>, und eine exportierte Makro-Datei hat sie leer. |
| `set_obs_help` | Alpenglow connects to OBS Studio over its WebSocket server (Tools, WebSocket Server Settings in OBS). | Alpenglow verbindet sich mit OBS Studio über dessen WebSocket-Server (in OBS: Werkzeuge, WebSocket-Servereinstellungen). |
| `set_obs_password_help` | Leave it empty to keep the saved password. | Leer lassen, um das gespeicherte Passwort zu behalten. |
| `set_plugin_err_no_manifest` | No plugin.json found | Keine plugin.json gefunden |
| `set_plugin_err_no_id` | No id in plugin.json | Keine id in der plugin.json |
| `set_plugin_err_bad_source` | That is neither a folder nor a GitHub URL | Das ist weder ein Ordner noch eine GitHub-URL |
| `set_plugin_needs` | A requirement is missing | Eine Voraussetzung fehlt |
| `set_plugin_refresh` | Reload the list of published plugins | Liste der veröffentlichten Plugins neu laden |
| `set_plugin_uninstall_confirm` | Uninstall "{name}"? Its folder is deleted. | "{name}" deinstallieren? Der Ordner wird gelöscht. |
| `set_plugin_panel_only` | This plugin has a panel that can only be shown in the classic interface. Its actions and services work here. | Dieses Plugin hat ein Panel, das nur in der klassischen Oberfläche angezeigt werden kann. Seine Aktionen und Dienste funktionieren hier. |
| `set_plugin_page_title` | Plugin page | Seite des Plugins |
| `plugin_page_timeout` | The plugin did not answer in time. | Das Plugin hat nicht rechtzeitig geantwortet. |
| `plugin_page_error` | The plugin reported an error: {err} | Das Plugin hat einen Fehler gemeldet: {err} |
| `plugin_page_retry` | Try again | Erneut versuchen |
| `plugin_page_notes` | Notes for the plugin's author ({n}) | Hinweise für den Autor des Plugins ({n}) |
| `plugin_page_empty` | This plugin's page is empty. | Die Seite dieses Plugins ist leer. |
| `set_plugin_author` | Author | Autor |
| `set_plugin_location` | Installed in | Installiert in |
| `set_plugin_requires` | Requires | Benötigt |
| `set_update_check` | Check for updates | Nach Updates suchen |
| `photo_hint_btn` | Use the original photo | Originalfoto übernehmen |
| `photo_hint_title` | This is a drawing. The device photos of Mountain's Base Camp can be taken over: Settings → Device photos & icons, then run the import there. | Das ist eine Zeichnung. Die Gerätefotos aus Mountains Base Camp lassen sich übernehmen: Einstellungen → Gerätefotos & Symbole, dort den Import starten. |
| `photo_hint_hide` | Hide this hint | Hinweis ausblenden |
| `photo_hint_show` | Show the hint on the drawings again | Hinweis auf den Zeichnungen wieder anzeigen |
| `set_photos_title` | Device photos | Gerätefotos |
| `set_photos_explain` | The photos are read from your own Mountain Base Camp and copied to your configuration. Alpenglow never ships them. | Die Fotos werden aus deinem eigenen Mountain Base Camp gelesen und in deine Konfiguration kopiert. Alpenglow liefert sie nie mit. |
| `set_photos_imported` | Using photos from {source} | Fotos aus {source} werden verwendet |
| `set_photos_none` | Not imported: the drawings are shown | Nicht importiert: es werden die Zeichnungen gezeigt |
| `set_photos_found` | Base Camp found in {path} | Base Camp gefunden in {path} |
| `set_photos_import_found` | Import from the installation found | Aus der gefundenen Installation importieren |
| `set_photos_import_folder` | Import from a folder… | Aus einem Ordner importieren… |
| `set_photos_pick` | Select the Base Camp folder | Base-Camp-Ordner wählen |
| `set_photos_remove` | Remove the photos | Fotos entfernen |
| `set_photos_done` | Device photos imported | Gerätefotos importiert |
| `set_photos_err_not_found` | No Mountain Base Camp installation found. Choose its folder. | Keine Mountain-Base-Camp-Installation gefunden. Wähle ihren Ordner. |
| `set_photos_err_no_images` | That folder has none of the device pictures. | In diesem Ordner sind keine Gerätebilder. |
| `set_photos_download` | Download from mountain.gg | Von mountain.gg herunterladen |
| `set_photos_download_confirm` | This downloads about 260 MB from Mountain's server. Only the device photos are kept; the download is deleted afterwards. | Das lädt etwa 260 MB vom Server von Mountain herunter. Nur die Gerätefotos bleiben erhalten; der Download wird danach gelöscht. |
| `set_photos_import_file` | Import from file (zip or msi)… | Aus Datei importieren (zip oder msi)… |
| `set_stage_download` | Downloading {pct}%… | Lade herunter {pct}%… |
| `set_stage_extract` | Unpacking {pct}%… | Entpacke {pct}%… |
| `set_stage_import` | Importing {pct}%… | Importiere {pct}%… |
| `set_dl_err_network` | Could not reach the server. Check your connection. | Der Server ist nicht erreichbar. Prüfe deine Verbindung. |
| `set_dl_err_not_found` | The file was not found on the server. | Die Datei wurde auf dem Server nicht gefunden. |
| `set_dl_err_bad_package` | The file is not a usable package. | Die Datei ist kein brauchbares Paket. |
| `set_packs_title` | Icon packs | Icon-Pakete |
| `set_packs_explain` | Ready-made icons you can put on DisplayPad keys. The Mountain pack has 57 icons. | Fertige Icons für DisplayPad-Tasten. Das Mountain-Paket hat 57 Icons. |
| `set_pack_mountain` | Mountain icon pack | Mountain-Icon-Paket |
| `set_pack_installed` | installed, {n} icons | installiert, {n} Icons |
| `set_pack_not_installed` | not installed | nicht installiert |
| `set_pack_install` | Install | Installieren |
| `set_pack_reinstall` | Install again | Erneut installieren |
| `set_pack_from_zip` | Install from a zip… | Aus einer Zip-Datei installieren… |
| `set_pack_remove` | Remove | Entfernen |

UI-3 (Everest Max), also in `strings.js`:

| key | English | German |
|---|---|---|
| `em_rail_rgb` | RGB | RGB |
| `em_rail_keys` | Key binding | Tastenbelegung |
| `em_rail_display` | Display Dial | Display Dial |
| `em_rail_settings` | Settings | Einstellungen |
| `em_no_device` | No Everest Max detected | Keine Everest Max erkannt |
| `em_effect_title` | Select effect | Effekt auswählen |
| `em_fx_static` | Static | Statisch |
| `em_fx_wave` | Colour wave | Farbwelle |
| `em_fx_tornado` | Tornado | Tornado |
| `em_fx_breathing` | Breathing | Atmung |
| `em_fx_reactive` | Reactive | Reaktiv |
| `em_fx_matrix` | Matrix | Matrix |
| `em_fx_custom` | Custom | Individuell |
| `em_fx_yeti` | Yeti mode | YETI MODE |
| `em_fx_off` | Off | Aus |
| `em_fx_nothing` | This effect has no settings. | Dieser Effekt hat keine Einstellungen. |
| `em_var_single` | Single colour | Eine Farbe |
| `em_var_rainbow` | Rainbow | Regenbogen |
| `em_var_dual` | Two colours | Zwei Farben |
| `em_colour_mode` | Colours | Farben |
| `em_colour1` | Colour | Farbe |
| `em_colour2` | Second colour | Zweite Farbe |
| `em_speed` | Speed | Geschwindigkeit |
| `em_brightness` | Brightness | Helligkeit |
| `em_direction` | Direction | Richtung |
| `em_apply` | Apply | Anwenden |
| `em_rgb_sending` | Sending to the keyboard… | Wird an die Tastatur gesendet… |
| `em_rgb_done` | Lighting applied | Beleuchtung angewendet |
| `em_rgb_failed` | Lighting failed: {err} | Beleuchtung fehlgeschlagen: {err} |
| `em_loading` | Loading… | Lädt… |
| `em_layout` | Key labels | Tastenbeschriftung |
| `em_key_led` | Key {key}, LED {n} | Taste {key}, LED {n} |
| `em_ring_led` | Ring LED {n} | Ring-LED {n} |
| `em_dock_name_prev` | Pre Track | Vorheriger Titel |
| `em_dock_name_next` | Next Track | Nächster Titel |
| `em_dock_name_play` | Play/Pause | Play/Pause |
| `em_dock_name_mute` | Mute | Stumm |
| `em_dock_name_scroll_l` | Scroll L | Nach links scrollen |
| `em_dock_name_scroll_r` | Scroll R | Nach rechts scrollen |
| `em_dock_help` | Custom mode must be active on the dial for the media dock buttons to work with alternative functions. | Der benutzerdefinierte Modus muss aktiv sein, damit die Media Dock-gebundenen Tasten mit alternativen Funktionen arbeiten können. |
| `em_picture_path` | Path of a picture file | Pfad einer Bilddatei |
| `em_flash_note` | A picture is written into the keyboard's flash: this takes 45 to 60 seconds. You can keep using the app meanwhile; do not unplug the keyboard. | Ein Bild wird in den Flash der Tastatur geschrieben: das dauert 45 bis 60 Sekunden. Die App bleibt währenddessen nutzbar; die Tastatur nicht abstecken. |
| `em_upload_btn` | Upload to D{d} | Auf D{d} hochladen |
| `em_upload_title` | Upload to D{d} | Auf D{d} hochladen |
| `em_upload_msg` | The picture is written into the keyboard's flash. This takes 45 to 60 seconds, Monitor Mode pauses meanwhile, and the keyboard must stay connected until it is done. | Das Bild wird in den Flash der Tastatur geschrieben. Das dauert 45 bis 60 Sekunden, der Monitor-Modus pausiert dabei, und die Tastatur muss bis zum Ende angeschlossen bleiben. |
| `em_upload_done` | D{d}: Picture written | D{d}: Bild geschrieben |
| `em_upload_same` | D{d} shows this picture already | D{d} zeigt dieses Bild bereits |
| `em_upload_failed` | D{d}: Upload failed: {err} | D{d}: Hochladen fehlgeschlagen: {err} |
| `em_job_rgb` | Sending lighting… | Beleuchtung wird gesendet… |
| `em_job_per_key` | Sending key colours… | Tastenfarben werden gesendet… |
| `em_job_persist` | Saving colours to the keyboard… | Farben werden in der Tastatur gespeichert… |
| `em_job_dbutton_upload` | Writing the picture to D{d}… | Bild wird auf D{d} geschrieben… |
| `em_job_main_upload` | Writing the picture to the display… | Bild wird auf das Display geschrieben… |
| `em_job_main_mode` | Switching the display… | Display wird umgeschaltet… |
| `em_job_time_sync` | Syncing the time… | Zeit wird abgeglichen… |
| `em_job_dial_reset` | Resetting the dial… | Drehrad wird zurückgesetzt… |
| `em_job_factory_reset` | Resetting the keyboard to factory settings… | Tastatur wird auf Werkseinstellungen zurückgesetzt… |
| `em_factory_done` | The keyboard is back to factory settings | Die Tastatur ist auf Werkseinstellungen zurückgesetzt |
| `em_factory_failed` | Factory reset failed: {err} | Zurücksetzen fehlgeschlagen: {err} |
| `em_job_reset_buttons` | Clearing the D-key actions in the flash… | D-Tasten-Aktionen im Flash werden gelöscht… |
| `em_job_command` | Running a controller command… | Controller-Befehl läuft… |
| `em_job_clean_start` | Starting Monitor Mode… | Monitor-Modus startet… |
| `em_job_dpush` | Writing a plugin picture to a D-key… | Plugin-Bild wird auf eine D-Taste geschrieben… |
| `em_job_board_read` | Reading the keyboard settings… | Tastatureinstellungen werden gelesen… |
| `em_job_board_write` | Saving the keyboard settings… | Tastatureinstellungen werden gespeichert… |
| `em_job_dbutton_push` | Writing a plugin picture to a D key… | Plugin-Bild wird auf eine D-Taste geschrieben… |
| `em_job_hold` | Waiting for the keyboard… | Wartet auf die Tastatur… |
| `em_job_per_key_preview` | Sending the preview… | Vorschau wird gesendet… |
| `em_job_other` | Working… | Arbeitet… |
| `em_job_retry` | retry {n} | neuer Versuch {n} |
| `em_main_same` | The display shows this picture already | Das Display zeigt dieses Bild bereits |
| `em_main_done` | Picture written to the display | Bild auf das Display geschrieben |
| `em_main_failed` | Upload failed: {err} | Hochladen fehlgeschlagen: {err} |
| `em_style_analog` | Analog | Analog |
| `em_style_digital` | Digital | Digital |
| `em_dd_title` | Display Dial | Display Dial |
| `em_dd_menus` | Show menus | Menüs anzeigen |
| `em_dd_menu_clock` | Clock | Uhr |
| `em_dd_menu_profile` | Profile | Profil |
| `em_dd_menu_rgb` | RGB mode | RGB-Modus |
| `em_dd_menu_volume` | Volume | Lautstärke |
| `em_dd_menu_brightness` | Brightness | Helligkeit |
| `em_dd_menu_pcinfo` | PC info | PC-Info |
| `em_dd_menu_apm` | APM counter | APM-Zähler |
| `em_dd_menu_custom` | Custom mode | Individueller Modus |
| `em_dd_color` | Menu colour | Menüfarbe |
| `em_dd_screensaver` | Screensaver after | Bildschirmschoner nach |
| `em_dd_turn_off` | Turn off after | Ausschalten nach |
| `em_dd_seconds` | seconds | Sekunden |
| `em_dd_loading` | Reading the settings from the keyboard… | Einstellungen werden von der Tastatur gelesen… |
| `em_dd_no_answer` | The keyboard did not answer, so these settings can't be changed right now: {err} | Die Tastatur hat nicht geantwortet, deshalb lassen sich diese Einstellungen gerade nicht ändern: {err} |
| `em_dd_reload` | Read again | Erneut lesen |
| `em_dd_failed` | Dial settings not saved: {err} | Drehrad-Einstellungen nicht gespeichert: {err} |
| `em_rail_macro` | Macro | Makro |
| `em_dd_custom_tip` | Custom mode must be active for the keys bound to the media dock to work with alternative functions | Der benutzerdefinierte Modus muss aktiv sein, damit die Media Dock-gebundenen Tasten mit alternativen Funktionen arbeiten können |
| `em_dd_clock_type` | Clock type | Uhren-Typ |
| `em_dd_screensaver_title` | Screensaver | Bildschirmschoner |
| `em_dd_screensaver_tip` | This picture appears on the Display Dial when it is not active. Configurable, the default is the MOUNTAIN logo | Dieses Bild erscheint auf der Display Dial, wenn sie nicht aktiv ist. Konfigurierbar, Standard ist das MOUNTAIN-Logo |
| `em_dd_s` | s | s |
| `em_dd_content` | Content | Inhalt |
| `em_dd_content_tip` | The default is the MOUNTAIN logo; replace it with a picture of your own or another function | Standard ist das MOUNTAIN-Logo; anklicken, um es durch ein eigenes Bild oder eine andere Funktion zu ersetzen |
| `em_dd_content_image` | Image | Bild |
| `em_dd_content_clock` | Clock | Uhr |
| `em_dd_content_timer` | Timer | Timer |
| `em_dd_content_stopwatch` | Stopwatch | Stoppuhr |
| `em_dd_content_volume` | Volume | Lautstärke |
| `em_dd_content_brightness` | Brightness | Helligkeit |
| `em_dd_content_cpu` | PC Info - CPU | PC Info - CPU |
| `em_dd_content_gpu` | PC Info - GPU | PC Info - GPU |
| `em_dd_content_hd` | PC Info - HDD | PC Info - HDD |
| `em_dd_content_network` | PC Info - Internet | PC Info - Internet |
| `em_dd_content_ram` | PC Info - RAM | PC Info - RAM |
| `em_dd_content_apm` | APM | APM |
| `em_dd_customize` | Customise | Individualisieren |
| `em_dd_reset` | Reset Display Dial | Display Dial zurücksetzen |
| `em_dd_reset_tip` | Affects the Display Dial configuration only | Betrifft ausschliesslich Display-Dial-Konfiguration |
| `em_dd_reset_confirm` | Reset the Display Dial's menus, menu colour, screensaver and turn-off to Base Camp's defaults? | Menüs, Menüfarbe, Bildschirmschoner und Ausschalten der Display Dial auf die Werte von Base Camp zurücksetzen? |
| `em_dd_reset_done` | Display Dial reset | Display Dial zurückgesetzt |
| `em_job_dock_read` | Reading the dial settings… | Drehrad-Einstellungen werden gelesen… |
| `em_job_dock_write` | Saving the dial settings… | Drehrad-Einstellungen werden gespeichert… |
| `em_pk_fx_tip` | Click keys to set individual RGB effects, or drag a selection frame to change the effects of several keys at once. | Klicke auf Keys um individuelle RGB-Effekte einzustellen oder ziehe ein Auswahlfenster um Effekte für mehrere Keys gleichzeitig zu ändern. |
| `em_ind_type` | Type | Typ |
| `em_ind_single` | Single colour | Einfarbig |
| `em_ind_dual` | Two colours | Zweifarbig |
| `em_ind_rainbow` | Rainbow | Regenbogen |
| `em_ind_swatch` | {type}, colour {n} | {type}, Farbe {n} |
| `em_ind_displays` | Displays | Displays |
| `em_ind_backlight` | Backlight | Hintergrundbeleuchtung |
| `em_ind_sync` | Sync displays | Displays synchronisieren |
| `em_ind_reset` | Reset | Reset |
| `em_ind_reset_title` | Reset Custom | Individuell zurücksetzen |
| `em_ind_reset_msg` | Every key and the ring LEDs become static white, on the keyboard too. This cannot be undone. | Alle Tasten und die Ring-LEDs werden statisch weiß, auch auf der Tastatur. Das lässt sich nicht rückgängig machen. |
| `em_job_per_key_fx` | Sending the key effects and saving them in the keyboard… | Tasteneffekte werden gesendet und in der Tastatur gespeichert… |
| `em_fw_title` | Firmware | Firmware |
| `em_fw_keyboard` | Keyboard | Tastatur |
| `em_fw_bootloader` | Bootloader | Bootloader |
| `em_fw_dock` | Media dock | Media Dock |
| `em_fw_numpad` | Numpad | Numpad |
| `em_fw_unknown` | unknown | unbekannt |
| `em_fw_read` | Read again | Erneut lesen |
| `em_fw_reading` | Reading the versions… | Versionen werden gelesen… |
| `em_fw_busy` | A picture is being written to the keyboard; read the versions again in a minute. | Gerade wird ein Bild in die Tastatur geschrieben; lies die Versionen in einer Minute erneut. |
| `em_fw_claimed` | Versions not read: another program holds the keyboard (a second copy of this app, OpenRGB or the like). Close it and open this page again. | Versionen nicht gelesen: Ein anderes Programm hält die Tastatur (eine zweite Kopie dieser App, OpenRGB oder Ähnliches). Schließe es und öffne diese Seite erneut. |
| `em_fw_failed` | Versions not read: {err} | Versionen nicht gelesen: {err} |
| `em_fw_help` | Read from the keyboard; Monitor Mode pauses for a moment. | Wird von der Tastatur gelesen; der Monitor-Modus pausiert dafür kurz. |
| `em_job_versions` | Reading the firmware versions… | Firmware-Versionen werden gelesen… |
| `em_mon_running` | Monitor Mode is running | Monitor-Modus läuft |
| `em_mon_paused` | Paused for a moment: the keyboard is busy with another job | Kurz pausiert: die Tastatur ist mit einem anderen Auftrag beschäftigt |
| `em_mon_starting` | Starting… | Startet… |
| `em_mon_off` | Monitor Mode is off | Monitor-Modus ist aus |
| `em_mon_error` | Monitor Mode stopped: {err} | Monitor-Modus gestoppt: {err} |
| `em_mon_ended` | Monitor Mode ended by itself (exit code {code}) | Monitor-Modus hat sich selbst beendet (Exit-Code {code}) |
| `em_mon_help` | Monitor Mode sends the numbers to the display and runs the D-key actions. A job such as an upload pauses it and brings it back. | Der Monitor-Modus sendet die Zahlen ans Display und führt die D-Tasten-Aktionen aus. Ein Auftrag wie ein Upload pausiert ihn und startet ihn danach wieder. |
| `ev_title` | Live display | Live-Anzeige |
| `ev_enable` | Show my own values on the keyboard display | Eigene Werte auf dem Tastatur-Display zeigen |
| `ev_help` | The display cannot show live text or pictures (that would write the keyboard's memory). It takes the numbers Monitor Mode sends, under its own label. Nothing is written to the keyboard's memory. Monitor Mode has to be running, and the dial has to show the chosen display. | Das Display zeigt live keinen Text und keine Bilder (das würde den Speicher der Tastatur beschreiben). Es nimmt die Zahlen, die der Monitor-Modus sendet, unter seiner eigenen Beschriftung. Es wird nichts in den Speicher der Tastatur geschrieben. Der Monitor-Modus muss laufen und das Dial muss die gewählte Anzeige zeigen. |
| `ev_src_timer` | Timer: percent left | Timer: Prozent übrig |
| `ev_src_timer_help` | The running timer that ends first (virtual pads, DisplayPad). | Der laufende Timer, der als Erster endet (virtuelle Pads, DisplayPad). |
| `ev_src_mic` | Microphone: 100 when muted, else 0 | Mikrofon: 100 wenn stumm, sonst 0 |
| `ev_src_mic_help` | The default microphone. | Das Standard-Mikrofon. |
| `ev_src_spotify` | Spotify: percent of the track played | Spotify: Prozent des Titels gespielt |
| `ev_src_spotify_help` | Needs the Spotify desktop app and gdbus. | Braucht die Spotify-Desktop-App und gdbus. |
| `ev_slot` | Show on display | Anzeigen unter |
| `ev_where` | On the dial, pick the display "{label}" to see it. | Am Dial die Anzeige "{label}" wählen, um es zu sehen. |
| `ev_now` | now {value} | jetzt {value} |
| `ev_st_off` | Off | Aus |
| `ev_st_running` | Sending | Sendet |
| `ev_st_locked` | Paused: the PC is locked | Pausiert: der PC ist gesperrt |
| `ev_st_monitor_off` | Waiting: Monitor Mode is not running | Wartet: der Monitor-Modus läuft nicht |
| `ev_slot_taken` | Two sources cannot use the same display. | Zwei Quellen können nicht dieselbe Anzeige nutzen. |
| `em_meters` | What Monitor Mode sends | Was der Monitor-Modus sendet |
| `em_m_cpu` | CPU | CPU |
| `em_m_ram` | RAM | RAM |
| `em_m_disk` | Disk | Festplatte |
| `em_m_net` | Network | Netzwerk |
| `em_m_volume` | Volume | Lautstärke |
| `em_sync_title` | Time | Zeit |
| `em_sync_help` | Sends the computer's time to the dial. | Sendet die Zeit des Computers an das Drehrad. |
| `em_sync_btn` | Sync time now | Zeit jetzt abgleichen |
| `em_sync_sending` | Syncing the time… | Zeit wird abgeglichen… |
| `em_sync_done` | Time synced | Zeit abgeglichen |
| `em_reset_title` | Clear Alpenglow actions | Alpenglow-Aktionen löschen |
| `em_reset_msg` | Writes the D-key actions into the keyboard's flash again, which clears the actions this app set. | Schreibt die D-Tasten-Aktionen erneut in den Flash der Tastatur und löscht damit die von dieser App gesetzten Aktionen. |
| `em_reset_btn` | Clear Alpenglow actions | Alpenglow-Aktionen löschen |
| `em_reset_sending` | Clearing Alpenglow actions… | Alpenglow-Aktionen werden gelöscht… |
| `ie_title` | Choose image | Bild auswählen |
| `ie_file` | File | Datei |
| `ie_browse` | Browse | Durchsuchen |
| `ie_yours` | Your pictures | Deine Bilder |
| `ie_category` | Images | Bilder |
| `ie_tools` | Picture tools | Bildwerkzeuge |
| `ie_rotate_left` | Rotate left | Nach links drehen |
| `ie_rotate_right` | Rotate right | Nach rechts drehen |
| `ie_flip` | Flip horizontally | Horizontal spiegeln |
| `ie_reset` | Reset | Zurücksetzen |
| `ie_fit` | Whole picture | Ganzes Bild |
| `ie_crop_hint` | Drag the frame to move it, its corners to make it bigger or smaller. Whole picture puts all of it in the frame; the rest stays black. | Rahmen ziehen zum Verschieben, an den Ecken größer oder kleiner ziehen. Ganzes Bild packt alles in den Rahmen, der Rest bleibt schwarz. |
| `ie_apply` | Apply | Anwenden |
| `ie_working` | Preparing… | Wird vorbereitet… |
| `ie_nopic` | Pick a picture with Browse, or from your pictures, to crop it. | Wähle mit Durchsuchen oder aus deinen Bildern ein Bild zum Zuschneiden. |
| `ie_loading` | Loading… | Wird geladen… |
| `ie_crop_box` | Crop box (arrow keys move it, + and - resize it) | Ausschnitt (Pfeiltasten verschieben, + und - ändern die Größe) |
| `ie_gif` | GIF · {n} frames: the crop applies to every frame | GIF · {n} Bilder: der Ausschnitt gilt für jedes Bild |
| `ie_delete` | Delete picture | Bild löschen |
| `ie_delete_confirm` | Delete "{name}" from your pictures? Keys that use it lose their picture. | "{name}" aus deinen Bildern löschen? Tasten, die es verwenden, verlieren ihr Bild. |
| `ie_err_too_large` | The picture is too big. | Das Bild ist zu groß. |
| `ie_err_too_many_frames` | The animation has too many frames. | Die Animation hat zu viele Bilder. |
| `ie_err_bad_format` | This is not a picture that can be read (jpg, png, bmp, gif or webp). | Das ist kein lesbares Bild (jpg, png, bmp, gif oder webp). |
| `ie_err_not_found` | The file is not there any more. | Die Datei gibt es nicht mehr. |
| `ie_err_bad_crop` | The crop box does not fit the picture. | Der Ausschnitt passt nicht zum Bild. |
| `ie_err_not_allowed` | Only your own pictures can be deleted. | Nur eigene Bilder können gelöscht werden. |

Existing keys reused (already in `lang/*.json`, no action): `ui_cancel`, `ui_ok`, `action_type_none`, `action_type_shell`, `action_type_url`, `action_type_folder`, `action_type_app`, `action_type_page`, `action_type_macro`, `action_type_keypress`, `action_type_text`, `action_type_set_key`, `action_type_text_hint`, `dp_keypress_hint_short`, `dp_new_page`, `dp_rename_page_btn`, `dp_delete_page_btn`, `dp_delete_page_title`, `dp_delete_page_confirm`, `dp_delete_page_referenced_warning`, `dp_delete_page_more`, `dp_delete_page_main_error`, `dp_ref_kind_action`, `dp_ref_kind_also_on_press`, `dp_ref_kind_double_click`, `dp_ref_kind_timeout`, `dp_page_name_title`, `dp_page_name_prompt`, `dp_rename_page_title`, `dp_insp_action`, `dp_insp_value`, `dp_on_double_click`, `dp_insp_image`, `dp_insp_pick_image`, `dp_insp_clear`, `dp_insp_browse`, `dp_brightness_label`, `dp_debounce_label`, `dp_min_ms_frame`, `dp_grid_hint`, `dp_act_saved`, `dp_uploading`, `dp_uploading_key`, `dp_animating`, `no_device_displaypad`, `no_device_hint`, `settings_title`, `settings_language`
| `set_pack_basecamp` | Base Camp icons (10 categories: Default, Adobe, DaVinci, OBS, Twitch, YouTube, Spotify, Zoom) | Base-Camp-Icons (10 Kategorien: Standard, Adobe, DaVinci, OBS, Twitch, YouTube, Spotify, Zoom) |
| `set_pack_basecamp_help` | Taken from your Base Camp installation if one is found, otherwise from the Base Camp package on mountain.gg. | Aus deiner Base-Camp-Installation, falls eine gefunden wird, sonst aus dem Base-Camp-Paket von mountain.gg. |
| `set_pack_from_file` | From a .zip or .msi… | Aus einer .zip- oder .msi-Datei… |
| `dp_insp_hint` | Hint on the page | Hinweis auf der Seite |
| `dp_insp_hint_ph` | A few words, shown when the page comes up | Ein paar Worte, erscheinen beim Seitenwechsel |
| `dp_on_hold` | When held | Beim Halten |
| `dp_hold_ms` | Held for (ms) | Halten ab (ms) |
| `dp_on_release` | On release | Beim Loslassen |
| `dp_on_press` | On press | Beim Drücken |
| `dp_repeat_held` | Repeat while held | Wiederholen, solange gehalten |
| `dp_repeat_every` | Every (ms) | Alle (ms) |
| `key_copy` | Copy | Kopieren |
| `key_copy_title` | Copy this key: its action, picture and text | Diese Taste kopieren: Aktion, Bild und Text |
| `key_paste` | Paste | Einfügen |
| `key_paste_title` | Put the copied key here (this key's action, picture and text are replaced) | Die kopierte Taste hier einsetzen (Aktion, Bild und Text dieser Taste werden ersetzt) |
| `key_copied` | Key {k} copied | Taste {k} kopiert |
| `key_pasted` | Pasted on key {k} | Auf Taste {k} eingefügt |
| `key_swapped` | Keys {a} and {b} changed places | Tasten {a} und {b} getauscht |
| `key_clip_empty` | Nothing copied yet | Noch nichts kopiert |
| `key_clip_page_other` | A key that goes to a page can only be pasted on the same pad | Eine Taste, die zu einer Seite führt, lässt sich nur auf demselben Pad einfügen |
| `key_clip_page_gone` | The page this key goes to no longer exists | Die Seite, zu der diese Taste führt, gibt es nicht mehr |
| `makalu_applied` | Applied | Angewendet |
| `makalu_custom_title` | Custom RGB | Custom RGB |
| `makalu_dpi_reset` | Reset | Zurücksetzen |
| `makalu_dpi_title` | DPI | DPI |
| `makalu_failed` | Failed | Fehlgeschlagen |
| `makalu_remap_btn_5` | Btn 5 | Taste 5 |
| `makalu_remap_btn_6` | Btn 6 | Taste 6 |
| `makalu_remap_btn_back` | Back | Zurück |
| `makalu_remap_btn_dpi` | DPI+ | DPI+ |
| `makalu_remap_btn_forward` | Forward | Vorwärts |
| `makalu_remap_btn_left` | Left Btn | Linke T. |
| `makalu_remap_btn_middle` | Middle Btn | Mittlere T. |
| `makalu_remap_btn_right` | Right Btn | Rechte T. |
| `makalu_remap_cat_dpi` | DPI | DPI |
| `makalu_remap_cat_mouse` | Mouse | Maus |
| `makalu_remap_cat_scroll` | Scroll | Scroll |
| `makalu_remap_cat_sniper` | Sniper | Sniper |
| `makalu_remap_category` | Category: | Kategorie: |
| `makalu_remap_fn_back` | Back | Zurück |
| `makalu_remap_fn_disabled` | Disabled | Deaktiviert |
| `makalu_remap_fn_dpi_minus` | DPI− | DPI− |
| `makalu_remap_fn_dpi_plus` | DPI+ | DPI+ |
| `makalu_remap_fn_forward` | Forward | Vorwärts |
| `makalu_remap_fn_left` | Left Button | Linke Taste |
| `makalu_remap_fn_middle` | Middle Button | Mittlere Taste |
| `makalu_remap_fn_right` | Right Button | Rechte Taste |
| `makalu_remap_fn_scroll_down` | Scroll Down | Scroll Down |
| `makalu_remap_fn_scroll_up` | Scroll Up | Scroll Up |
| `makalu_remap_fn_sniper` | DPI Sniper | DPI Sniper |
| `makalu_remap_function` | Function: | Funktion: |
| `makalu_remap_keep_btn` | Keep | Behalten |
| `makalu_remap_keep_text` | Left button remapped.
Reverting in {n}s... | Linke Taste umbelegt.
Wird in {n}s zurückgesetzt... |
| `makalu_remap_keep_title` | Keep Assignment? | Belegung beibehalten? |
| `makalu_remap_reverted` | Reverted | Zurückgesetzt |
| `makalu_remap_sniper_dpi` | Sniper DPI: | Sniper DPI: |
| `makalu_reset_btn` | Reset | Zurücksetzen |
| `makalu_rgb_apply` | Apply to Mouse | Auf Maus anwenden |
| `makalu_rgb_brightness` | Brightness | Helligkeit |
| `makalu_rgb_color1` | Colour 1 | Farbe 1 |
| `makalu_rgb_color2` | Colour 2 | Farbe 2 |
| `makalu_rgb_direction` | Direction | Richtung |
| `makalu_rgb_left` | Left | Links |
| `makalu_rgb_presets` | Presets | Voreinstellungen |
| `makalu_rgb_right` | Right | Rechts |
| `makalu_rgb_speed` | Speed | Geschwindigkeit |
| `makalu_setting_angle` | Angle Snapping | Winkelkorrektur |
| `makalu_setting_debounce` | Button Response | Reaktionszeit |
| `makalu_setting_header` | MOUSE | MAUS |
| `makalu_setting_high` | High | Hoch |
| `makalu_setting_liftoff` | Lift-Off | Lift-Off |
| `makalu_setting_low` | Low | Niedrig |
| `makalu_setting_poll` | Polling Rate | Abtastrate |
| `mk_absent` | {model} is not connected | {model} ist nicht verbunden |
| `mk_angle_on` | Angle snapping on | Winkelkorrektur an |
| `mk_btn_title` | Button {n} · {name} | Taste {n} · {name} |
| `mk_busy` | The mouse is still busy with the last lighting change. | Die Maus ist noch mit der letzten Lichtänderung beschäftigt. |
| `mk_buttons_label` | Mouse buttons | Maustasten |
| `mk_buttons_title` | Buttons | Tasten |
| `mk_color` | Colour | Farbe |
| `mk_debounce_help` | Time a button press is held back to filter out double clicks. | So lange wird ein Tastendruck zurückgehalten, um Doppelklicks zu filtern. |
| `mk_discard` | Discard changes | Änderungen verwerfen |
| `mk_dpi_active` | Active | Aktiv |
| `mk_dpi_active_n` | Make level {n} the active one | Stufe {n} zur aktiven Stufe machen |
| `mk_dpi_help` | From {min} to {max} DPI in steps of {step}. Values are rounded to the nearest step. | Von {min} bis {max} DPI in Schritten von {step}. Werte werden auf den nächsten Schritt gerundet. |
| `mk_dpi_level` | Level {n} | Stufe {n} |
| `mk_dpi_read` | Read from mouse | Von der Maus lesen |
| `mk_effect_pick` | Select effect | Effekt auswählen |
| `mk_fill_all` | Set all LEDs to | Alle LEDs setzen auf |
| `mk_fill_btn` | Fill | Füllen |
| `mk_fx_breathing` | Breathing | Atmung |
| `mk_fx_custom` | Custom | Individuell |
| `mk_fx_off` | Off | Aus |
| `mk_fx_off_help` | Switches the lighting off. | Schaltet die Beleuchtung aus. |
| `mk_fx_rainbow` | Rainbow | Farbwelle |
| `mk_fx_responsive` | Responsive | Reaktiv |
| `mk_fx_rgb_breathing` | RGB breathing | RGB-Atmung |
| `mk_fx_static` | Static | Statisch |
| `mk_fx_yeti` | Yeti mode | Yeti-Modus |
| `mk_led_n` | LED {n} | LED {n} |
| `mk_left_warn` | Taking away the left click has to be confirmed within a few seconds, otherwise it is put back. | Wird die linke Taste umbelegt, muss das innerhalb weniger Sekunden bestätigt werden, sonst wird es zurückgesetzt. |
| `mk_legend_changed` | Changed from default | Vom Standard abweichend |
| `mk_legend_default` | Default | Standard |
| `mk_op_angle_snapping` | Angle snapping | Winkelkorrektur |
| `mk_op_custom` | Custom LEDs | Individuelle LEDs |
| `mk_op_debounce` | Button response | Tastenreaktion |
| `mk_op_dpi` | DPI | DPI |
| `mk_op_lift_off` | Lift-off | Abhebehöhe |
| `mk_op_lighting` | Lighting | Beleuchtung |
| `mk_op_polling_rate` | Polling rate | Abfragerate |
| `mk_op_remap` | Button assignment | Tastenbelegung |
| `mk_preset_delete_msg` | Delete the preset "{name}"? | Preset "{name}" löschen? |
| `mk_preset_delete_title` | Delete preset | Preset löschen |
| `mk_preset_help` | Loading a preset only fills the editor; Apply sends it to the mouse. | Ein Preset zu laden füllt nur den Editor; Übernehmen sendet es an die Maus. |
| `mk_preset_loaded` | Preset loaded. Apply to send it to the mouse. | Preset geladen. Übernehmen sendet es an die Maus. |
| `mk_preset_name` | Name of the preset | Name des Presets |
| `mk_preset_save` | Save as… | Speichern als… |
| `mk_preset_save_title` | Save preset | Preset speichern |
| `mk_preset_saved` | Preset saved | Preset gespeichert |
| `mk_rail_buttons` | Button assignment | Tastenbelegung |
| `mk_rail_rgb` | RGB | RGB |
| `mk_rail_settings` | Settings | Einstellungen |
| `mk_remap_reverting` | Time is up, putting the old function back… | Die Zeit ist um, die alte Funktion wird zurückgesetzt… |
| `mk_remap_undo` | Undo | Rückgängig |
| `mk_reset_all` | Reset all buttons | Alle Tasten zurücksetzen |
| `mk_reset_done` | Buttons reset to the defaults | Tasten auf Standard zurückgesetzt |
| `mk_reset_msg` | Put every button back to its default function? This is saved here; the mouse keeps what it has until a button is assigned again. | Jede Taste auf ihre Standardfunktion zurücksetzen? Das wird hier gespeichert; die Maus behält ihre Belegung, bis eine Taste neu belegt wird. |
| `mk_reset_title` | Reset buttons | Tasten zurücksetzen |
| `mk_select_hint` | Select a button on the mouse or in the list. | Wähle eine Taste an der Maus oder in der Liste. |
| `mk_sensor_help` | Shows what was last applied from here; the mouse itself is not read. | Zeigt, was zuletzt von hier angewendet wurde; die Maus selbst wird nicht gelesen. |
| `mk_sniper_help` | Sniper DPI applies while the button is held, at least {min}. | Die Sniper-DPI gelten, solange die Taste gehalten wird, mindestens {min}. |
| `mk_speed_fast` | Fast | Schnell |
| `mk_speed_medium` | Medium | Mittel |
| `mk_speed_slow` | Slow | Langsam |
| `ui_delete` | Delete | Löschen |
| `ui_load` | Load | Laden |
| `monitor_title` | Monitor Mode | Monitor-Modus |
| `monitor_start` | Start Monitor Mode | Monitor-Modus starten |
| `monitor_stop` | Stop Monitor Mode | Monitor-Modus stoppen |
| `reset_buttons_done` | Alpenglow actions cleared ✓ | Alpenglow-Aktionen gelöscht ✓ |
| `reset_buttons_error` | Flash error | Flash-Fehler |
| `reset_buttons_note` | Note: only clears actions set in this app. Key remaps set in Mountain's Base Camp (e.g. Shift+Tab, Suspend) are stored in the keyboard's firmware and can only be removed in Mountain's Base Camp. | Hinweis: löscht nur in dieser App gesetzte Aktionen. In Mountains Base Camp gesetzte Tastenumbelegungen (z. B. Shift+Tab, Suspend) liegen in der Firmware der Tastatur und lassen sich nur dort entfernen. |
| `custom_rgb_all_black` | All Black | Alle schwarz |
| `custom_rgb_all_white` | All White | Alle weiß |
| `custom_rgb_apply` | Apply to Keyboard | Auf Tastatur anwenden |
| `custom_rgb_brightness_short` | Brightness | Helligkeit |
| `custom_rgb_deselect` | Deselect | Abwählen |
| `custom_rgb_fill` | Fill Selected | Auswahl füllen |
| `custom_rgb_key_color` | Key Colour | Tastenfarbe |
| `custom_rgb_select_all` | Select All | Alle auswählen |
| `custom_rgb_selected` | {n} key(s) selected | {n} Taste(n) ausgewählt |
| `custom_rgb_title` | Custom RGB: Per Key | Custom RGB: Einzeltasten |
| `custom_rgb_undo` | ↩ Undo | ↩ Rückgängig |
| `e60_not_connected` | Not connected | Nicht verbunden |
| `e60_side_follows` | With this effect the side LEDs run with the keys. A colour of their own is possible with Static and Custom. | Bei diesem Effekt laufen die seitlichen LEDs mit den Tasten mit. Eine eigene Farbe geht bei Statisch und Individuell. |
| `e60_side_static` | Gives the 44-LED ring a colour of its own; the keys keep the static colour and brightness. | Gibt dem 44-LED-Rahmen eine eigene Farbe; die Tasten behalten die statische Farbe und Helligkeit. |
| `e60_connected` | Connected | Verbunden |
| `e60_detect` | Detect again | Erneut erkennen |
| `e60_effect_custom_sub` | Per key | Je Taste |
| `e60_effects_title` | Effects | Effekte |
| `e60_info_layout` | Layout | Layout |
| `e60_info_model` | Model | Modell |
| `e60_info_state` | Connection | Verbindung |
| `e60_info_title` | Keyboard | Tastatur |
| `e60_key_space` | Space | Leertaste |
| `e60_layout_help` | ANSI or ISO is read from the keyboard. The lighting is saved and sent again when the keyboard is plugged in. | ANSI oder ISO wird von der Tastatur gelesen. Die Beleuchtung wird gespeichert und beim Anstecken erneut gesendet. |
| `e60_layout_is` | {layout} layout | {layout}-Layout |
| `e60_no_controls` | This effect has nothing to set. | Dieser Effekt hat nichts einzustellen. |
| `e60_nothing_saved` | No lighting saved yet; the keyboard keeps its own. | Noch keine Beleuchtung gespeichert; die Tastatur behält ihre eigene. |
| `e60_perkey_hint` | Click selects, Ctrl+click adds, Shift+click selects a range, Alt+click picks a key's colour. | Klick wählt, Strg+Klick fügt hinzu, Umschalt+Klick wählt einen Bereich, Alt+Klick übernimmt die Farbe einer Taste. |
| `e60_perkey_label` | Everest 60 keys and side ring | Tasten und Seitenring der Everest 60 |
| `e60_rail_rgb` | RGB | RGB |
| `e60_rail_settings` | Settings | Einstellungen |
| `e60_reapply` | Apply saved lighting | Gespeicherte Beleuchtung anwenden |
| `e60_ring_led` | Side ring LED {n} | Seitenring-LED {n} |
| `e60_select_ring` | Select ring | Ring auswählen |
| `mp_act_saved` | M{k}: Action saved | M{k}: Aktion gespeichert |
| `mp_apply_colors` | Apply colours | Farben anwenden |
| `mp_custom_hint` | Custom lights each key in the colour you gave it. Pick a key on the left, choose its colour, then apply. | Custom leuchtet jede Taste in der Farbe, die du ihr gibst. Links eine Taste wählen, Farbe setzen, dann anwenden. |
| `mp_dir_ccw` | Counter-clockwise | Gegen den Uhrzeigersinn |
| `mp_dir_cw` | Clockwise | Im Uhrzeigersinn |
| `mp_dir_down` | Down | Runter |
| `mp_dir_left` | Left | Links |
| `mp_dir_right` | Right | Rechts |
| `mp_dir_up` | Up | Hoch |
| `mp_effect_breathing` | Breathing | Atmen |
| `mp_effect_custom` | Custom | Custom |
| `mp_effect_matrix` | Matrix | Matrix |
| `mp_effect_off` | Off | Aus |
| `mp_effect_reactive_a` | Reactive A | Reaktiv A |
| `mp_effect_reactive_b` | Reactive B | Reaktiv B |
| `mp_effect_reactive_c` | Reactive C | Reaktiv C |
| `mp_effect_static` | Static | Statisch |
| `mp_effect_tornado` | Tornado | Tornado |
| `mp_effect_wave` | Wave | Welle |
| `mp_effect_yeti` | Yeti | Yeti |
| `mp_failed` | MacroPad connection lost: {err} | MacroPad-Verbindung verloren: {err} |
| `mp_grid_label` | MacroPad keys | MacroPad-Tasten |
| `mp_hint_app` | Program to start | Programm, das gestartet wird |
| `mp_hint_folder` | Folder to open in the file manager | Ordner, der im Dateimanager geöffnet wird |
| `mp_hint_keypress` | Key combination, e.g. ctrl+shift+m | Tastenkombination, z. B. ctrl+shift+m |
| `mp_hint_macro` | Name of a macro from the Macros screen | Name eines Makros aus dem Makro-Bildschirm |
| `mp_hint_obs` | scene:<name>, record or stream | scene:<Name>, record oder stream |
| `mp_hint_shell` | Command to run, e.g. flatpak run com.spotify.Client | Befehl, der ausgeführt wird, z. B. flatpak run com.spotify.Client |
| `mp_hint_url` | Address to open in the browser | Adresse, die im Browser geöffnet wird |
| `mp_key_color_of` | Colour of key M{n} | Farbe der Taste M{n} |
| `mp_key_title` | Key M{n} · Binding | Taste M{n} · Bindung |
| `mp_open_failed` | Could not open the MacroPad: {err} | MacroPad konnte nicht geöffnet werden: {err} |
| `mp_rail_rgb` | RGB | RGB |
| `mp_ready` | MacroPad ready | MacroPad bereit |
| `mp_save_device` | Save to pad | Auf dem Pad speichern |
| `mp_save_failed` | Not saved: {err} | Nicht gespeichert: {err} |
| `mp_save_help` | Save to pad keeps the lighting on the MacroPad when it runs without Alpenglow. | Auf dem Pad speichern behält die Beleuchtung im MacroPad, auch ohne Alpenglow. |
| `mp_saved` | Saved on the pad ✓ | Auf dem Pad gespeichert ✓ |
| `mp_type_missing` | Bound to “{type}”, which is not installed here | Belegt mit „{type}“, das hier nicht installiert ist |
| `no_device_keyboard` | No keyboard detected | Kein Keyboard erkannt |
| `no_device_macropad` | No MacroPad detected | Kein MacroPad erkannt |
| `rgb_applied` | RGB applied ✓ | RGB gesetzt ✓ |
| `rgb_apply` | Apply | Anwenden |
| `rgb_applying` | Applying… | Anwenden… |
| `rgb_brightness_label` | Brightness: | Helligkeit: |
| `rgb_cmode_dual` | Dual | Zweifarbig |
| `rgb_cmode_rainbow` | Rainbow | Regenbogen |
| `rgb_cmode_single` | Single | Einfarbig |
| `rgb_color1_label` | Colour 1: | Farbe 1: |
| `rgb_color2_label` | Colour 2: | Farbe 2: |
| `rgb_colormode_label` | Colour mode: | Farbmodus: |
| `rgb_direction_label` | Direction: | Richtung: |
| `rgb_error` | Error | Fehler |
| `rgb_speed_label` | Speed: | Geschwindigkeit: |
| `side_leds_apply` | Apply Side LEDs | Seitliche LEDs anwenden |
| `side_leds_color_label` | Colour: | Farbe: |
| `side_leds_hint` | Lights the 44-LED perimeter ring in one colour. Uses custom RGB mode and keeps your last per-key colours on the main keys; a running effect above is replaced (re-apply it to switch back). | Färbt den 44-LED-Rahmen einheitlich. Nutzt Custom-RGB-Mode und behält die zuletzt gesetzten Per-Key-Farben der Haupttasten; ein laufender Effekt oben wird ersetzt (zum Zurückschalten neu anwenden). |
| `side_leds_title` | Side LEDs | Seitliche LEDs |
| `dp_insp_from_library` | From library | Aus der Bibliothek |
| `dp_lib_filter` | Show | Anzeigen |
| `dp_lib_all` | All | Alle |
| `dp_lib_own` | My pictures | Eigene Bilder |
| `dp_lib_empty` | Nothing here yet. Pictures you give a key are kept in the library, and icon packs from the Settings show up here too. | Noch nichts da. Bilder, die du einer Taste gibst, bleiben in der Bibliothek, und Icon-Packs aus den Einstellungen erscheinen ebenfalls hier. |
| `shell_update_toast` | Alpenglow {ver} is available | Alpenglow {ver} ist verfügbar |
| `shell_update_open` | Show | Anzeigen |
| `plugin_updates_one` | An update is available for 1 plugin | Für 1 Plugin gibt es ein Update |
| `plugin_updates_many` | Updates are available for {n} plugins | Für {n} Plugins gibt es Updates |
| `plugin_updates_show` | Show | Anzeigen |
| `ui_update_short` | Update {ver} | Update {ver} |
| `kbf_label` | Keyboard | Tastatur |
| `kbf_dial` | Dial | Drehregler |
| `kbf_space` | Space | Leertaste |
| `kbf_legend_standard` | Standard | Standard |
| `kbf_legend_selected` | Selected | Ausgewählt |
| `kbf_legend_assigned` | Assigned | Belegt |
| `kbf_legend_disabled` | Disabled | Deaktiviert |
| `kbl_title` | Keyboard layout | Tastaturlayout |
| `kbl_label` | Keyboard layout | Tastaturlayout |
| `kbl_auto` | Automatic (detected: {name}) | Automatisch (erkannt: {name}) |
| `kbl_help` | The keyboard does not tell its layout, so the pictures use the system's layout unless you choose one. | Die Tastatur meldet ihr Layout nicht, die Bilder nutzen daher das Layout des Systems, wenn du keines wählst. |
| `kbl_shape` | Shape: {shape}. | Form: {shape}. |
| `kbl_saved` | Keyboard layout saved | Tastaturlayout gespeichert |
| `kbl_us` | English (US) | Englisch (US) |
| `kbl_uk` | English (UK) | Englisch (UK) |
| `kbl_de` | German | Deutsch |
| `kbl_fr` | French | Französisch |
| `kbl_it` | Italian | Italienisch |
| `kbl_nordic` | Nordic | Nordisch |
| `kbl_es` | Spanish | Spanisch |
| `kbl_pt` | Portuguese | Portugiesisch |
| `kbl_he` | Hebrew | Hebräisch |
| `kbl_ko` | Korean | Koreanisch |
| `kbf_no_numpad` | No numpad attached: the display keys D1-D4 sit on it. | Kein Numpad angeschlossen: die Display-Tasten D1-D4 sitzen darauf. |
| `mod_title` | Numpad and media dock | Numpad und Media Dock |
| `mod_numpad` | Numpad | Numpad |
| `mod_dock` | Media dock | Media Dock |
| `mod_auto` | Automatic | Automatisch |
| `mod_on` | Attached | Angeschlossen |
| `mod_off` | Not attached | Nicht angeschlossen |
| `mod_help` | The keyboard does not always report its modules. Automatic uses its answer when it gives one, otherwise both are shown. | Die Tastatur meldet ihre Module nicht immer. Automatisch nutzt ihre Antwort, wenn sie eine gibt, sonst werden beide gezeigt. |
| `mod_source_device` | Shown as the keyboard reports. | Angezeigt, wie die Tastatur es meldet. |
| `mod_source_setting` | Shown as set here. | Angezeigt, wie hier eingestellt. |
| `mod_source_assumed` | Assumed: the keyboard has not reported its modules. | Angenommen: die Tastatur hat ihre Module nicht gemeldet. |
| `action_type_clock` | Clock | Uhr |
| `action_type_pc_info` | PC info | PC-Info |
| `action_type_timer` | Timer | Timer |
| `action_type_stopwatch` | Stopwatch | Stoppuhr |
| `action_type_counter` | Counter | Zähler |
| `action_type_http` | HTTP request | HTTP-Anfrage |
| `action_type_mqtt` | MQTT publish | MQTT senden |
| `action_type_http_hint` | Sends a web request when the key is pressed. | Sendet beim Tastendruck eine Web-Anfrage. |
| `action_type_mqtt_hint` | Publishes a message to an MQTT broker when the key is pressed. | Sendet beim Tastendruck eine Nachricht an einen MQTT-Broker. |
| `action_type_profile` | Switch profile | Profil wechseln |
| `action_type_profile_hint` | Switches a device to one of its profiles, or to the next or previous one, when the key is pressed. | Schaltet beim Tastendruck ein Gerät auf eines seiner Profile um, oder auf das nächste oder vorherige. |
| `net_method` | Method | Methode |
| `net_url` | Address (http or https) | Adresse (http oder https) |
| `net_body` | Body (text or JSON, optional) | Inhalt (Text oder JSON, optional) |
| `net_headers` | Headers (one per line: Name: value) | Header (einer pro Zeile: Name: Wert) |
| `net_headers_ph` | Authorization: Bearer <token> | Authorization: Bearer <Token> |
| `net_http_help` | Home Assistant: use a long-lived access token in the header Authorization: Bearer <token>. Discord: post to a channel's webhook address with the body {"content": "Hello"}. A red flash on the key means an error or no answer within 5 seconds. Headers are secret: a phone sees them as <hidden>. | Home Assistant: nimm einen langlebigen Zugriffstoken im Header Authorization: Bearer <Token>. Discord: sende an die Webhook-Adresse eines Kanals mit dem Inhalt {"content": "Hallo"}. Ein rotes Blinken der Taste heißt Fehler oder keine Antwort in 5 Sekunden. Header sind geheim: Ein Handy sieht sie als <hidden>. |
| `net_host` | Broker address | Broker-Adresse |
| `net_port` | Port | Port |
| `net_user` | User (optional) | Benutzer (optional) |
| `net_password` | Password (optional) | Passwort (optional) |
| `net_topic` | Topic | Topic |
| `net_payload` | Message | Nachricht |
| `net_retain` | Retain the message on the broker | Nachricht im Broker behalten (retain) |
| `net_mqtt_help` | Plain MQTT 3.1.1 without encryption, QoS 0. A red flash on the key means the broker refused or did not answer within 5 seconds. The password is secret: a phone sees it as <hidden>. | Einfaches MQTT 3.1.1 ohne Verschlüsselung, QoS 0. Ein rotes Blinken der Taste heißt: Der Broker hat abgelehnt oder nicht in 5 Sekunden geantwortet. Das Passwort ist geheim: Ein Handy sieht es als <hidden>. |
| `profile_default_name` | Default profile | Standardprofil |
| `profile_new_name` | Profile {n} | Profil {n} |
| `profile_copy_suffix` |  copy |  Kopie |
| `profile_key_device` | Device | Gerät |
| `profile_key_profile` | Profile | Profil |
| `profile_key_next` | Next profile | Nächstes Profil |
| `profile_key_previous` | Previous profile | Vorheriges Profil |
| `profile_key_page` | Then show this page (DisplayPad) | Danach diese Seite zeigen (DisplayPad) |
| `profile_key_page_ph` | Page name, empty for none | Seitenname, leer für keine |
| `profile_key_missing` | {name} (missing) | {name} (fehlt) |
| `profile_key_help` | The next and previous profile follow the order of the profiles page and start over at the end. A red flash on the key means the profile no longer exists. In a macro, the steps after this one already run on the new profile. | Nächstes und vorheriges Profil folgen der Reihenfolge der Profile-Seite und fangen am Ende von vorn an. Ein rotes Blinken der Taste heißt: Das Profil gibt es nicht mehr. In einem Makro laufen die Schritte danach schon im neuen Profil. |
| `action_type_spotify` | Spotify | Spotify |
| `action_type_spotify_hint` | Controls the Spotify app on this computer: play, skip, a playlist, its own volume, or the song on the key. | Steuert die Spotify-App auf diesem Computer: Wiedergabe, Titelwechsel, eine Playlist, ihre eigene Lautstärke oder den Titel auf der Taste. |
| `macro_step_spotify` | Spotify | Spotify |
| `spotify_op` | Action | Aktion |
| `spotify_op_play_pause` | Play / Pause | Start / Pause |
| `spotify_op_previous` | Previous song | Vorheriger Titel |
| `spotify_op_next` | Next song | Nächster Titel |
| `spotify_op_play_uri` | Play a song, album, playlist or artist | Titel, Album, Playlist oder Künstler abspielen |
| `spotify_op_song_info` | Show the song (title, artist, cover) | Titel anzeigen (Titel, Künstler, Cover) |
| `spotify_op_volume_up` | Spotify volume up | Spotify lauter |
| `spotify_op_volume_down` | Spotify volume down | Spotify leiser |
| `spotify_op_volume_mute` | Spotify mute on / off | Spotify stumm an / aus |
| `spotify_op_volume_set` | Set Spotify volume | Spotify-Lautstärke setzen |
| `spotify_uri` | Spotify address | Spotify-Adresse |
| `spotify_uri_ph` | spotify:playlist:... or an open.spotify.com link | spotify:playlist:... oder ein open.spotify.com-Link |
| `spotify_step` | Step in percent | Schritt in Prozent |
| `spotify_level` | Volume in percent | Lautstärke in Prozent |
| `spotify_help` | Works with the Spotify app on this computer, with no Spotify account. The volume keys change only Spotify's own volume, not the system volume. A red flash on the key means Spotify is closed, plays nothing, or the address is wrong. | Arbeitet mit der Spotify-App auf diesem Computer, ohne Spotify-Konto. Die Lautstärke-Tasten ändern nur die Lautstärke von Spotify selbst, nicht die des Systems. Ein rotes Blinken der Taste heißt: Spotify ist nicht gestartet, spielt nichts oder die Adresse stimmt nicht. |
| `spotify_pack_picture` | Base Camp picture | Base-Camp-Bild |
| `spotify_pack_picture_named` | Base Camp picture: {name} | Base-Camp-Bild: {name} |
| `dp_clock_face` | Clock face | Zifferblatt |
| `dp_clock_digital` | Digital | Digital |
| `dp_clock_analog` | Analog | Analog |
| `dp_clock_hours` | Hours | Stundenformat |
| `dp_clock_24h` | 24 hours | 24 Stunden |
| `dp_clock_12h` | 12 hours (AM/PM) | 12 Stunden (AM/PM) |
| `dp_clock_seconds` | Seconds | Sekunden |
| `dp_timer_hours` | Hours | Stunden |
| `dp_timer_minutes` | Minutes | Minuten |
| `dp_timer_seconds` | Seconds | Sekunden |
| `dp_timer_sound` | Play a sound at zero | Beim Ablauf einen Ton spielen |
| `dp_counter_step` | Step | Schritt |
| `dp_counter_start` | Start value | Startwert |
| `dp_timer_hint` | A press starts and pauses. Press twice quickly to reset. | Ein Druck startet und pausiert. Zweimal schnell drücken setzt zurück. |
| `dp_stopwatch_hint` | A press starts and pauses. Press twice quickly to reset. | Ein Druck startet und pausiert. Zweimal schnell drücken setzt zurück. |
| `dp_counter_hint` | A press adds the step. Press twice quickly to go back to the start value. | Ein Druck zählt den Schritt dazu. Zweimal schnell drücken setzt auf den Startwert zurück. |
| `action_type_status` | Status key | Statustaste |
| `status_kind` | Shows | Zeigt |
| `status_kind_mic_mute` | Microphone mute | Mikrofon stumm |
| `status_kind_speaker_mute` | Speaker mute | Lautsprecher stumm |
| `status_kind_caps_lock` | Caps Lock | Feststelltaste (Caps Lock) |
| `status_kind_num_lock` | Num Lock | Num-Taste (Num Lock) |
| `status_kind_obs_record` | OBS recording | OBS-Aufnahme |
| `status_kind_obs_stream` | OBS streaming | OBS-Stream |
| `status_on` | on | an |
| `status_off` | off | aus |
| `status_unavailable` | not available | nicht verfügbar |
| `status_picture_on` | Picture when on | Bild bei an |
| `status_picture_off` | Picture when off | Bild bei aus |
| `status_picture_default` | Drawn look | Gezeichnetes Bild |
| `status_hint` | A press switches it. The key shows the current state and follows changes made elsewhere. | Ein Druck schaltet um. Die Taste zeigt den aktuellen Zustand und folgt Änderungen von anderswo. |
| `dp_pcinfo_cpu` | CPU load | CPU-Auslastung |
| `dp_pcinfo_ram` | Memory (RAM) | Arbeitsspeicher (RAM) |
| `dp_pcinfo_disk` | Disk (/) | Datenträger (/) |
| `dp_pcinfo_net` | Network (MB/s) | Netzwerk (MB/s) |
| `dp_pcinfo_gpu` | GPU load | GPU-Auslastung |
| `dp_pcinfo_cpu_temp` | CPU temperature | CPU-Temperatur |
| `dp_energy_title` | Energy saving | Energiesparen |
| `dp_auto_off_label` | Turn off after | Ausschalten nach |
| `dp_auto_off_help` | After this long without a key press the keys go dark. The next press only turns them back on. | Nach dieser Zeit ohne Tastendruck werden die Tasten dunkel. Der nächste Druck schaltet sie nur wieder ein. |
| `dp_saver_label` | Screensaver after | Bildschirmschoner nach |
| `dp_saver_pick` | Choose a picture or GIF | Bild oder GIF wählen |
| `dp_saver_no_picture` | No picture chosen | Kein Bild gewählt |
| `dp_saver_help` | After that long without a key press the pad shows this picture over the whole panel. The next press brings the keys back and does nothing else. A GIF plays at its own speed. | Nach so langer Zeit ohne Tastendruck zeigt das Pad dieses Bild über das ganze Panel. Der nächste Druck holt die Tasten zurück und löst sonst nichts aus. Ein GIF läuft in seiner eigenen Geschwindigkeit. |
| `dp_unit_hours` | Hours | Stunden |
| `dp_unit_minutes` | Minutes | Minuten |
| `dp_unit_seconds` | Seconds | Sekunden |
| `dp_auto_off_zero` | Enter a time of at least one second. | Gib eine Zeit von mindestens einer Sekunde ein. |
| `dp_lock_title` | Lock screen and sleep | Bildschirm sperren |
| `dp_lock_label` | While the computer is locked or asleep | Während der PC gesperrt ist oder schläft |
| `dp_lock_none` | Nothing (the pages stay) | Nichts (die Seiten bleiben) |
| `dp_lock_clock` | Clock | Uhr |
| `dp_lock_picture` | Own picture | Eigenes Bild |
| `dp_lock_logo` | Alpenglow logo | Alpenglow-Logo |
| `dp_lock_off` | Off | Aus |
| `dp_lock_help` | When the computer locks or goes to sleep, the DisplayPad shows a clock, your own picture or the Alpenglow logo across its keys, or turns off. Unlocking brings the page back; meanwhile the keys do nothing. | Wenn der PC gesperrt wird oder in den Ruhezustand geht, zeigt das DisplayPad über alle Tasten eine Uhr, dein eigenes Bild oder das Alpenglow-Logo, oder es schaltet sich aus. Beim Entsperren kehrt die Seite zurück; bis dahin tun die Tasten nichts. |
| `dp_lock_pick` | Choose picture | Bild wählen |
| `dp_lock_no_picture` | No picture chosen | Kein Bild gewählt |
| `dp_lock_preview` | Preview | Vorschau |
| `dp_lock_unwatched` | This desktop's lock and sleep signals cannot be followed (gdbus is missing), so the pad keeps its pages. | Die Sperr- und Ruhezustandssignale dieses Desktops können nicht verfolgt werden (gdbus fehlt), das Pad behält daher seine Seiten. |
| `home_no_devices` | No device is plugged in. Plug one in and it shows up here. | Kein Gerät angeschlossen. Steck eins an, dann erscheint es hier. |
| `set_tab_media` | Device photos & icons | Gerätefotos & Symbole |
| `cp_title` | Colour picker | Farbauswahl |
| `cp_field` | Saturation and brightness | Sättigung und Helligkeit |
| `cp_hue` | Hue | Farbton |
| `cp_saved` | Saved colours | Gespeicherte Farben |
| `cp_save` | Save this colour | Diese Farbe speichern |
| `cp_remove` | Remove the chosen saved colour | Gewählte gespeicherte Farbe entfernen |
| `emk_bindings` | Bindings | Bindungen |
| `emk_fn_label` | Function | Funktion |
| `emk_select` | Click a key in the picture to bind it. | Eine Taste im Bild anklicken, um sie zu belegen. |
| `emk_fn_default` | Default | Standard |
| `emk_fn_disable` | Disable | Deaktivieren |
| `emk_fn_os` | OS commands | Betriebssystem-Kommandos |
| `emk_fn_url` | Run browser | Browser starten |
| `emk_fn_app` | Run program | Programm ausführen |
| `emk_fn_folder` | Open folder | Ordner öffnen |
| `emk_macro_gone` | a deleted macro | ein gelöschtes Makro |
| `emk_fn_macro` | Run macro | Makro ausführen |
| `emk_fn_media` | Media | Medien |
| `emk_fn_shortcut` | Keyboard shortcuts | Tastenkombinationen |
| `emk_fn_hotkey` | Hotkey switch | Hotkey-Wechsel |
| `emk_fn_mouse` | Mouse | Maus |
| `emk_fn_profile` | Profile | Profil |
| `emk_fn_obs` | OBS | OBS |
| `emk_os_taskmgr` | Task manager | Task-Manager |
| `emk_os_calculator` | Calculator | Rechner |
| `emk_os_explorer` | Run Explorer | Explorer ausführen |
| `emk_os_lock` | Lock computer | Computer sperren |
| `emk_os_shutdown` | Shut down | Herunterfahren |
| `emk_os_sleep` | Sleep | Energiesparmodus |
| `emk_os_hibernate` | Hibernate | Ruhezustand |
| `emk_media_play_pause` | Play/Pause | Play/Pause |
| `emk_media_stop` | Stop | Stop |
| `emk_media_prev` | Previous track | Vorheriger Track |
| `emk_media_next` | Next track | Nächster Track |
| `emk_media_vol_up` | Volume + | Lautstärke + |
| `emk_media_vol_down` | Volume - | Lautstärke - |
| `emk_media_mute` | Mute | Stumm |
| `emk_mouse_left` | Left button | Linke Taste |
| `emk_mouse_right` | Right button | Rechte Taste |
| `emk_mouse_middle` | Middle button | Mittlere Taste |
| `emk_mouse_forward` | Forward | Vorwärts |
| `emk_mouse_back` | Back | Zurück |
| `emk_mouse_wheel_up` | Scroll up | Hochscrollen |
| `emk_mouse_wheel_down` | Scroll down | Runterscrollen |
| `emk_profile_p1` | Profile 1 | Profil 1 |
| `emk_profile_p2` | Profile 2 | Profil 2 |
| `emk_profile_p3` | Profile 3 | Profil 3 |
| `emk_profile_p4` | Profile 4 | Profil 4 |
| `emk_profile_p5` | Profile 5 | Profil 5 |
| `emk_profile_cycle` | Profile cycle | Profilzyklus |
| `emk_dkey_name` | Display key {n} | Display-Taste {n} |
| `emk_profile_prev` | Previous Profile | Vorheriges Profil |
| `emk_profile_next` | Next Profile | Nächstes Profil |
| `emk_mods` | Modifiers | Zusatztasten |
| `emk_mod_ctrl` | CTRL | STRG |
| `emk_mod_shift` | SHIFT | UMSCHALT |
| `emk_mod_alt` | ALT | ALT |
| `emk_mod_win` | WIN | WIN |
| `emk_key` | Key | Taste |
| `emk_key_ph` | Press a key | Taste drücken |
| `emk_url` | URL | URL |
| `emk_path` | Path | Pfad |
| `emk_reset` | Back to Default | Auf Standard zurücksetzen |
| `emk_no_free_fkey` | At most {max} keys can run something in the app (each through an F-key between F13 and F24), and all {max} are taken. | Höchstens {max} Tasten können etwas in der App auslösen (je über eine F-Taste zwischen F13 und F24), und alle {max} sind belegt. |
| `emk_app_note` | The key sends {f}; the app runs the action when it hears {f} ({n} of {max} still free). | Die Taste sendet {f}; die App führt die Aktion aus, wenn sie {f} hört (noch {n} von {max} frei). |
| `emk_in_keyboard` | The macro is written into the keyboard and runs without the app too. | Das Makro steht in der Tastatur und läuft auch ohne die App. |
| `emk_listener_denied` | The app may not read the keyboard's input device (/dev/input). Install the current 99-mountain.rules and plug the keyboard in again. | Die App darf das Eingabegerät der Tastatur nicht lesen (/dev/input). Die aktuelle 99-mountain.rules installieren und die Tastatur neu anstecken. |
| `emk_dkey_app_note` | D1 to D4 run an action while Monitor Mode is on. | D1 bis D4 führen eine Aktion aus, solange der Monitor-Modus läuft. |
| `emk_dock_app_note` | What the dock buttons send for an action is not known yet: it is saved, but pressing does nothing yet. | Was die Dock-Tasten für eine Aktion senden, ist noch nicht bekannt: Sie wird gespeichert, ein Druck löst aber noch nichts aus. |
| `emk_no_macros` | No macros yet: create one under Settings → Macros. | Noch keine Makros: unter Einstellungen → Makros anlegen. |
| `emk_write_failed` | Key binding not written: {err} | Tastenbelegung nicht geschrieben: {err} |
| `emk_pick_picture` | Choose the picture for D{d} | Bild für D{d} wählen |
| `emk_key_backspace` | Backspace | Rücktaste |
| `emk_key_enter` | Enter | Enter |
| `emk_key_shift` | Shift | Umschalt |
| `emk_key_win` | Win | Win |
| `emk_key_menu` | Menu | Menü |
| `em_job_keymap` | Writing the key binding… | Tastenbelegung wird geschrieben… |
| `prof_rail` | Profile | Profile |
| `prof_list_title` | Your profiles | Deine Profile |
| `prof_import` | Import | Importieren |
| `prof_export` | Export | Exportieren |
| `prof_new` | New profile | Neues Profil |
| `prof_active_label` | Active profile | Aktives Profil |
| `prof_rename` | Rename | Umbenennen |
| `prof_program_label` | Activate this profile when this program starts: | Profil aktivieren, wenn dieses Programm gestartet wird: |
| `prof_program_none` | No program chosen | Kein Programm gewählt |
| `prof_program_clear` | Remove program | Programm entfernen |
| `prof_browse` | Browse | Durchsuchen |
| `prof_duplicate` | Duplicate | Duplizieren |
| `prof_reset` | Reset to default settings | Auf Standardeinstellungen zurücksetzen |
| `prof_reset_ok` | Reset | Zurücksetzen |
| `prof_reset_confirm` | Reset "{name}" to the default settings? Its key binding, lighting and pictures are lost. | "{name}" auf die Standardeinstellungen zurücksetzen? Tastenbelegung, Beleuchtung und Bilder gehen verloren. |
| `prof_reset_done` | "{name}" was reset | "{name}" wurde zurückgesetzt |
| `prof_delete` | Delete profile | Profil löschen |
| `prof_delete_confirm` | Delete profile "{name}"? | Profil "{name}" löschen? |
| `prof_picture_change` | Change picture | Bild ändern |
| `prof_picture_remove` | Remove picture | Bild entfernen |
| `prof_main_picture` | main picture | Hauptbild |
| `prof_sending` | Sending pictures: {what} ({n}/{total}) | Bilder werden übertragen: {what} ({n}/{total}) |
| `prof_active_kbd` | {name} is now the active keyboard profile | {name} ist jetzt das aktive Tastatur-Profil |
| `prof_active_mouse` | {name} is now the active mouse profile | {name} ist jetzt das aktive Maus-Profil |
| `prof_active_pad` | {name} is now the active DisplayPad profile | {name} ist jetzt das aktive DisplayPad-Profil |
| `prof_migrated` | {n} profiles taken over from the old version | {n} Profile aus der alten Version übernommen |
| `prof_migrated_skipped` | {n} old profiles not taken over: Settings, Import 3.x profile | {n} alte Profile nicht übernommen: Einstellungen, 3.x-Profil importieren |
| `prof_imported` | Profile "{name}" imported | Profil "{name}" importiert |
| `prof_exported` | Profile exported: {file} | Profil exportiert: {file} |
| `prof_err_unknown_device` | Unknown device | Unbekanntes Gerät |
| `prof_err_no_adapter` | This device has no profile support yet | Dieses Gerät unterstützt noch keine Profile |
| `prof_err_not_found` | Profile not found | Profil nicht gefunden |
| `prof_err_limit` | No more profiles fit on this device | Mehr Profile passen nicht auf dieses Gerät |
| `prof_err_last_profile` | The last profile cannot be deleted | Das letzte Profil kann nicht gelöscht werden |
| `prof_err_bad_name` | Please enter a different name | Bitte einen anderen Namen eingeben |
| `prof_err_bad_picture` | This picture cannot be used | Dieses Bild kann nicht verwendet werden |
| `prof_err_bad_file` | This file is not a profile | Diese Datei ist kein Profil |
| `prof_err_wrong_device` | This profile is for another device | Dieses Profil gehört zu einem anderen Gerät |
| `prof_err_no_data` | There is nothing to export yet | Es gibt noch nichts zu exportieren |
| `prof_err_snapshot_failed` | The device's settings could not be read | Die Einstellungen des Geräts konnten nicht gelesen werden |
| `prof_err_busy` | A profile change is already running | Ein Profilwechsel läuft bereits |
| `settings_profiles_hint` | Profiles are on each device's page now (the "Profile" entry). Old 3.x profile folders can still be imported here. | Profile gibt es jetzt auf der Seite jedes Geräts (Eintrag "Profile"). Übrig gebliebene 3.x-Profilordner lassen sich hier noch importieren. |
| `settings_import3` | Import 3.x profile… | 3.x-Profil importieren… |
| `settings_import3_title` | Choose a 3.x profile folder | 3.x-Profilordner wählen |
| `settings_import3_done` | {n} profiles imported: {names} | {n} Profile importiert: {names} |
| `settings_import3_none` | Nothing was imported | Es wurde nichts importiert |

## DisplayPad fullscreen (dp-keys.js)

| key | English | German |
|---|---|---|
| `dp_fullscreen_remove` | Remove fullscreen | Vollbild entfernen |
| `dp_fullscreen_removed` | Fullscreen removed | Vollbild entfernt |
| `dp_fullscreen_badge` | Fullscreen picture | Vollbild-Bild |
| `dp_fullscreen_badge_gif` | Fullscreen GIF | Vollbild-GIF |

Existing keys reused (already in `lang/*.json`): `dp_fullscreen`, `dp_pick_fullscreen`, `dp_fullscreen_gif`, `dp_fullscreen_static`.

## DisplayPad start-up picture (dp-settings.js)

| key | English | German |
|---|---|---|
| `dp_startup_title` | Start-up picture | Startbild |
| `dp_startup_help` | The picture the DisplayPad shows when it is plugged in (800 x 240). It is stored in the DisplayPad. | Das Bild, das der DisplayPad beim Einstecken zeigt (800 × 240). Es wird im DisplayPad gespeichert. |
| `dp_startup_pick` | Choose picture… | Bild wählen… |
| `dp_startup_logo` | Alpenglow logo | Alpenglow-Logo |
| `dp_startup_preview` | Last start-up picture written | Zuletzt geschriebenes Startbild |
| `dp_startup_unknown` | The current one cannot be read from the pad | Das aktuelle lässt sich nicht aus dem DisplayPad lesen |
| `dp_startup_confirm_title` | Save start-up picture | Startbild speichern |
| `dp_startup_confirm` | The start-up picture is stored permanently in the DisplayPad. The Mountain logo cannot be restored afterwards. | Das Startbild wird dauerhaft im DisplayPad gespeichert. Das Mountain-Logo kann danach nicht wiederhergestellt werden. |
| `dp_startup_save` | Save | Speichern |
| `dp_startup_writing` | Writing the start-up picture… (about 10 seconds, do not unplug) | Startbild wird geschrieben… (ca. 10 Sekunden, nicht abziehen) |
| `dp_startup_done` | Start-up picture saved. It shows the next time the DisplayPad is plugged in. | Startbild gespeichert. Es erscheint beim nächsten Einstecken. |
| `dp_startup_failed` | Start-up picture not saved: {err} | Startbild nicht gespeichert: {err} |
| `ui_close` | Close | Schließen |
| `upd_history_btn` | Version history | Versionsverlauf |
| `upd_history_title` | Version history | Versionsverlauf |
| `upd_history_installed` | installed | installiert |
| `upd_history_available` | available | verfügbar |
| `upd_history_empty` | This installation has no version history. | Diese Installation hat keinen Versionsverlauf. |
| `upd_history_english` | The version notes are written in English. | Die Versionshinweise gibt es nur auf Englisch. |
| `upd_whats_new` | What's new | Was ist neu? |
| `upd_updated_toast` | Updated to {ver}. | Auf {ver} aktualisiert. |
| `settings_ui_classic` | Switch to the classic interface | Zur klassischen Ansicht wechseln |
| `settings_ui_classic_hint` | The interface of 3.x (formerly BaseCamp Linux). You can come back in its settings. | Die Oberfläche von 3.x (früher BaseCamp Linux). Zurück geht es in ihren Einstellungen. |
| `settings_ui_classic_confirm` | Alpenglow starts again in the classic interface. Your settings stay as they are. | Alpenglow startet neu in der klassischen Ansicht. Deine Einstellungen bleiben, wie sie sind. |
| `settings_ui_restart` | Restart | Neu starten |
| `settings_ui_classic_btn` | Classic interface | Klassische Ansicht |
| `remote_pads` | Pads | Pads |
| `remote_displaypad` | DisplayPad | DisplayPad |
| `remote_grid` | {rows} × {cols} keys | {rows} × {cols} Tasten |
| `remote_real_pad` | The pad on the PC | Das Pad am PC |
| `remote_virtual_pad` | Virtual pad | Virtuelles Pad |
| `remote_no_pads` | No pads yet. Create a virtual pad in Alpenglow on the PC, or plug in the DisplayPad. | Noch keine Pads. Lege in Alpenglow am PC ein virtuelles Pad an oder schließe das DisplayPad an. |
| `remote_hold_hint` | Long press a key to change it. | Lange auf eine Taste drücken, um sie zu ändern. |
| `remote_home_hint` | Tip: put this page on your home screen (browser menu, "Add to Home screen"). | Tipp: Lege diese Seite auf den Startbildschirm (Browsermenü, "Zum Startbildschirm hinzufügen"). |
| `remote_back` | Back to the pads | Zurück zu den Pads |
| `remote_prev_page` | Previous page | Vorherige Seite |
| `remote_next_page` | Next page | Nächste Seite |
| `remote_page_of` | Page {n} of {count} | Seite {n} von {count} |
| `remote_fullscreen` | Full screen | Vollbild |
| `remote_fullscreen_exit` | Leave full screen | Vollbild beenden |
| `remote_key` | Key {n} | Taste {n} |
| `remote_locked` | The PC is locked. Unlock it to press keys from the phone. | Der PC ist gesperrt. Entsperre ihn, um vom Handy aus Tasten zu drücken. |
| `remote_dp_absent` | The DisplayPad is not connected. | Das DisplayPad ist nicht angeschlossen. |
| `remote_pad_gone` | This pad was deleted on the PC. | Dieses Pad wurde am PC gelöscht. |
| `remote_press_failed` | The key could not be pressed: {err} | Die Taste ließ sich nicht drücken: {err} |
| `remote_offline` | No connection to the PC. Is Alpenglow running and remote access on? | Keine Verbindung zum PC. Läuft Alpenglow und ist der Fernzugriff an? |
| `remote_retry` | Try again | Erneut versuchen |
| `remote_loading` | Loading… | Lädt… |
| `remote_pair_title` | Pair this phone | Dieses Handy koppeln |
| `remote_pair_intro` | In Alpenglow on the PC, open remote access in the settings, choose "Pair a device" and type the code shown there. | Öffne in Alpenglow am PC in den Einstellungen den Fernzugriff, wähle "Gerät koppeln" und gib den Code ein, der dort steht. |
| `remote_pair_code` | Code | Code |
| `remote_pair_btn` | Pair | Koppeln |
| `remote_pairing` | Pairing… | Wird gekoppelt… |
| `remote_pair_wrong` | Wrong or expired code. Ask the PC for a new one. | Falscher oder abgelaufener Code. Lass dir am PC einen neuen geben. |
| `remote_pair_failed` | Pairing failed: {err} | Koppeln fehlgeschlagen: {err} |
| `remote_unpaired` | This phone is no longer paired with the PC. | Dieses Handy ist nicht mehr mit dem PC gekoppelt. |
| `vp_rail` | Virtual pads | Virtuelle Pads |
| `vp_new_pad` | New pad | Neues Pad |
| `vp_pad_name_title` | New virtual pad | Neues virtuelles Pad |
| `vp_pad_name_prompt` | Name of the pad: | Name des Pads: |
| `vp_tpl_hint` | Start with an empty pad or a ready-made one. You can change every key afterwards. | Starte mit einem leeren Pad oder einem fertigen. Jede Taste lässt sich danach ändern. |
| `vp_tpl_empty` | Empty | Leer |
| `vp_tpl_empty_desc` | A blank pad. You add the keys yourself. | Ein leeres Pad. Die Tasten fügst du selbst hinzu. |
| `vp_tpl_pages` | {n} pages | {n} Seiten |
| `vp_tpl_left_out` | Without {names} (Settings > Features) some of its keys are left out. | Ohne {names} (Einstellungen > Funktionen) fehlen einige ihrer Tasten. |
| `vp_tpl_start` | Start from {name} | Mit {name} beginnen |
| `vp_tpl_load_err` | The ready-made pads could not be loaded: {err} | Die fertigen Pads konnten nicht geladen werden: {err} |
| `tpl_media` | Media | Medien |
| `tpl_media_desc` | Play, skip, volume and mute keys, with mic and speaker mute. | Tasten für Wiedergabe, Titelwechsel, Lautstärke und Stummschaltung, mit Mikrofon und Lautsprecher stumm. |
| `tpl_obs` | OBS | OBS |
| `tpl_obs_desc` | A key for each OBS scene, and record and stream status. | Eine Taste für jede OBS-Szene, dazu Aufnahme- und Stream-Status. |
| `tpl_ha` | Home Assistant example | Home-Assistant-Beispiel |
| `tpl_ha_desc` | Keys that call Home Assistant. Fill in your address, token and entities. | Tasten, die Home Assistant aufrufen. Trage Adresse, Token und Geräte ein. |
| `tpl_timers` | Timers | Zeitgeber |
| `tpl_timers_desc` | A 5 minute timer, a 25 minute timer, a stopwatch and a counter. | Ein 5-Minuten-Timer, ein 25-Minuten-Timer, eine Stoppuhr und ein Zähler. |
| `tpl_streaming` | Streaming | Streaming |
| `tpl_streaming_desc` | Mic mute, record and stream status, a scene, a timer and a text. | Mikrofon stumm, Aufnahme- und Stream-Status, eine Szene, ein Timer und ein Text. |
| `tpl_prev` | Previous | Vorheriger |
| `tpl_play` | Play/Pause | Play/Pause |
| `tpl_next` | Next | Nächster |
| `tpl_mute` | Mute | Stumm |
| `tpl_vol_down` | Volume - | Leiser |
| `tpl_vol_up` | Volume + | Lauter |
| `tpl_ha_toggle` | Light on/off | Licht |
| `tpl_ha_on` | Light on | Licht an |
| `tpl_ha_off` | Light off | Licht aus |
| `tpl_ha_scene` | Scene | Szene |
| `tpl_ha_switch` | Switch | Schalter |
| `tpl_ha_fan` | Fan | Lüfter |
| `tpl_ha_cover` | Cover | Rollo |
| `tpl_ha_script` | Script | Skript |
| `tpl_more` | More | Mehr |
| `tpl_back` | Back | Zurück |
| `tpl_page_lights` | Lights | Lampen |
| `tpl_page_switches` | Switches | Schalter |
| `tpl_brb` | Back soon | Gleich da |
| `tpl_spotify` | Spotify | Spotify |
| `tpl_spotify_desc` | Play, skip, song info, volume and one playlist key for the Spotify app. | Wiedergabe, Titelwechsel, Titelanzeige, Lautstärke und eine Playlist-Taste für die Spotify-App. |
| `tpl_sp_prev` | Previous | Zurück |
| `tpl_sp_play` | Play/Pause | Play/Pause |
| `tpl_sp_next` | Next | Weiter |
| `tpl_sp_vol_down` | Volume - | Leiser |
| `tpl_sp_vol_up` | Volume + | Lauter |
| `tpl_sp_mute` | Mute | Stumm |
| `tpl_sp_uri` | Playlist | Playlist |
| `vp_rename_pad_title` | Rename pad | Pad umbenennen |
| `vp_rename_pad` | Rename {name} | {name} umbenennen |
| `vp_delete_pad` | Delete {name} | {name} löschen |
| `vp_delete_pad_title` | Delete pad | Pad löschen |
| `vp_delete_pad_msg` | Delete "{name}" with all its pages and keys? | "{name}" mit allen Seiten und Tasten löschen? |
| `vp_empty` | No virtual pad yet. Build one here and press its keys from your phone or with the mouse. | Noch kein virtuelles Pad. Bau hier eins und drück seine Tasten am Handy oder mit der Maus. |
| `vp_page` | Page | Seite |
| `vp_new_page` | New page | Neue Seite |
| `vp_rows` | Rows | Zeilen |
| `vp_cols` | Columns | Spalten |
| `vp_edit` | Edit | Bearbeiten |
| `vp_hint_press` | A click presses the key. Right click or long press: change it. | Ein Klick drückt die Taste. Rechtsklick oder lange drücken: Taste ändern. |
| `vp_hint_edit` | A click picks the key to change. | Ein Klick wählt die Taste zum Ändern. |
| `vp_grid_label` | Keys of {name} | Tasten von {name} |
| `vp_text_saved` | Text on key {k} saved | Text auf Taste {k} gespeichert |
| `vp_home_eyebrow` | No DisplayPad? | Kein DisplayPad? |
| `vp_home_title` | Build a virtual pad | Virtuelles Pad bauen |
| `vp_home_btn` | Build | Bauen |
| `vp_win_open` | Open as window | Als Fenster öffnen |
| `vp_win_show` | Show the window | Fenster zeigen |
| `vp_win_open_pad` | Open {name} as window | {name} als Fenster öffnen |
| `vp_win_is_open` | In a window | Im Fenster |
| `vp_win_on_top` | Always on top | Immer im Vordergrund |
| `vp_win_close` | Close window | Fenster schließen |
| `vp_win_gone` | This pad no longer exists. The window closes. | Dieses Pad gibt es nicht mehr. Das Fenster schließt sich. |
| `vp_win_failed` | The pad could not be loaded: {err} | Das Pad ließ sich nicht laden: {err} |
| `rset_rail` | Remote access | Fernzugriff |
| `rset_title` | Remote access | Fernzugriff |
| `rset_enabled` | Remote access for phones | Fernzugriff für Handys |
| `rset_intro` | Phones in this network open the pads of this PC in their browser and press the keys. Only from the home network: connections from outside are turned away. | Handys in diesem Netzwerk öffnen die Pads dieses PCs im Browser und drücken die Tasten. Nur aus dem Heimnetz: Verbindungen von außen werden abgewiesen. |
| `rset_port` | Port | Port |
| `rset_port_in_use` | Port {port} is in use by another program. | Port {port} wird von einem anderen Programm benutzt. |
| `rset_cannot_listen` | Remote access cannot use port {port}: {err} | Der Fernzugriff kann Port {port} nicht nutzen: {err} |
| `rset_try_again` | Try again | Erneut versuchen |
| `rset_unencrypted` | Use it in a network you trust: the connection is not encrypted. | Nutze ihn in einem Netzwerk, dem du vertraust: die Verbindung ist nicht verschlüsselt. |
| `rset_allow_shell` | Phones may set shell commands | Handys dürfen Shell-Befehle festlegen |
| `rset_allow_shell_help` | Covers shell, program and plugin actions. Even without it, keys and texts a phone sets can type on this PC: pair only your own devices. | Gilt für Shell-, Programm- und Plugin-Aktionen. Auch ohne können Tasten und Texte, die ein Handy festlegt, auf diesem PC tippen: kopple nur deine eigenen Geräte. |
| `rset_allow_locked` | Phones may press keys while the PC is locked | Handys dürfen Tasten drücken, während der PC gesperrt ist |
| `rset_allow_locked_help` | Keys then also run while the session is locked. | Tasten laufen dann auch, während die Sitzung gesperrt ist. |
| `rset_lock_unwatched` | The lock of this session cannot be followed here, so keys also run while the PC is locked. | Die Sperre dieser Sitzung kann hier nicht verfolgt werden, Tasten laufen deshalb auch bei gesperrtem PC. |
| `rset_pair` | Pair a device | Gerät koppeln |
| `rset_pair_off` | Switch remote access on to pair a device. | Schalte den Fernzugriff ein, um ein Gerät zu koppeln. |
| `rset_pair_how` | Scan the QR code with the phone's camera, or open an address below on the phone and type the code. | Scanne den QR-Code mit der Kamera des Handys oder öffne eine Adresse unten auf dem Handy und gib den Code ein. |
| `rset_code` | Code | Code |
| `rset_expires_in` | Valid for {time} | Noch {time} gültig |
| `rset_expired` | The code has run out. | Der Code ist abgelaufen. |
| `rset_addresses` | Addresses | Adressen |
| `rset_no_address` | No network address found. Is the PC in a network? | Keine Netzwerkadresse gefunden. Ist der PC in einem Netzwerk? |
| `rset_firewall_hint` | If the phone cannot open the page, allow port {port} (TCP) in the PC's firewall. | Öffnet das Handy die Seite nicht, gib Port {port} (TCP) in der Firewall des PCs frei. |
| `rset_address_hint` | If the phone loses the pairing after the PC got a new address, pair again with the code, or give the PC a fixed address in your router. | Verliert das Handy die Kopplung, weil der PC eine neue Adresse bekommen hat, kopple es erneut mit dem Code oder gib dem PC in deinem Router eine feste Adresse. |
| `rset_qr_label` | QR code for {url} | QR-Code für {url} |
| `rset_pair_done` | Done | Fertig |
| `rset_paired_toast` | {name} is paired. | {name} ist gekoppelt. |
| `rset_devices` | Paired devices | Gekoppelte Geräte |
| `rset_no_devices` | No device paired yet. | Noch kein Gerät gekoppelt. |
| `rset_device_dates` | Paired {paired} · last seen {seen} | Gekoppelt {paired} · zuletzt gesehen {seen} |
| `rset_rename` | Rename {name} | {name} umbenennen |
| `rset_rename_title` | Rename device | Gerät umbenennen |
| `rset_rename_prompt` | Name of the device: | Name des Geräts: |
| `rset_remove` | Remove {name} | {name} entfernen |
| `rset_remove_title` | Remove device | Gerät entfernen |
| `rset_remove_msg` | Remove "{name}"? This phone can then no longer press keys until it is paired again. | "{name}" entfernen? Dieses Handy kann dann keine Tasten mehr drücken, bis es neu gekoppelt ist. |
| `rset_remove_btn` | Remove | Entfernen |
| `rset_shell_confirm_title` | Allow shell commands from phones? | Shell-Befehle von Handys erlauben? |
| `rset_shell_confirm_msg` | A paired phone can then run any command on this PC as you: it can read and delete your files and install software. Allow it only if you trust every device you pair. | Ein gekoppeltes Handy kann dann jeden Befehl auf diesem PC als du ausführen: es kann deine Dateien lesen und löschen und Software installieren. Erlaube es nur, wenn du jedem Gerät vertraust, das du koppelst. |
| `rset_shell_allow` | Allow | Erlauben |
| `bugrep_btn` | Make a bug report… | Fehlerbericht erstellen… |
| `bugrep_title` | Bug report | Fehlerbericht |
| `bugrep_intro` | One ZIP for a GitHub issue: the logs, your system, the devices seen, the plugins and your settings with private things taken out. Look at the files below before you save. | Eine ZIP für ein GitHub-Issue: die Logs, dein System, die gesehenen Geräte, die Plugins und deine Einstellungen ohne private Angaben. Sieh dir unten die Dateien an, bevor du speicherst. |
| `bugrep_hidden` | Left out or shown as <hidden>: remote pairing tokens and devices, shell and app commands, macro and text actions, typed keys of macros, URLs, HTTP headers and passwords. Your home folder is written ~, your user and host name are replaced. | Weggelassen oder als <hidden> gezeigt: Kopplungs-Token und Geräte der Fernbedienung, Shell- und App-Befehle, Makro- und Text-Aktionen, getippte Tasten in Makros, URLs, HTTP-Header und Passwörter. Dein Home-Ordner steht als ~, Benutzer- und Rechnername sind ersetzt. |
| `bugrep_files` | {n} files, {size} | {n} Dateien, {size} |
| `bugrep_loading` | Collecting the files… | Dateien werden gesammelt… |
| `bugrep_save` | Save the ZIP… | ZIP speichern… |
| `bugrep_saved` | Bug report saved ({n} files). Attach it to your GitHub issue. | Fehlerbericht gespeichert ({n} Dateien). Hänge ihn an dein GitHub-Issue an. |
| `bugrep_err` | The bug report failed: {err} | Der Fehlerbericht ist fehlgeschlagen: {err} |
| `bugrep_kind_info` | System | System |
| `bugrep_kind_log` | Log | Log |
| `bugrep_kind_settings` | Settings | Einstellungen |
| `backup_dlg_facts` | From version {ver}, made {date}: {n} files, {size}. | Von Version {ver}, erstellt {date}: {n} Dateien, {size}. |
| `backup_dlg_auto` | Your current settings are saved first, beside this file, as {file}. | Deine aktuellen Einstellungen werden zuerst neben dieser Datei gesichert, als {file}. |
| `backup_dlg_restart` | The application restarts afterwards. Your devices stop for a moment. The remote pairing of your phones stays as it is. | Danach startet die Anwendung neu. Deine Geräte pausieren kurz. Die Kopplung deiner Handys bleibt, wie sie ist. |
| `backup_dlg_plugins` | This backup holds {n} plugin code files. They run when the application starts. Restore only a backup you made or trust. | Dieses Backup enthält {n} Plugin-Code-Dateien. Sie laufen beim Start der Anwendung. Stelle nur ein Backup wieder her, das du selbst gemacht hast oder dem du vertraust. |
| `backup_dlg_ignored` | Not taken from the file: {n} private files (remote pairing, logs). | Nicht aus der Datei übernommen: {n} private Dateien (Kopplung, Logs). |
| `backup_dlg_go` | Restore and restart | Wiederherstellen und neu starten |
| `backup_restoring` | Restoring… | Wird wiederhergestellt… |
| `backup_restored` | Restored {n} files. The application restarts now. | {n} Dateien wiederhergestellt. Die Anwendung startet neu. |
| `backup_restored_manual` | Restored {n} files. Restart the application to apply them. | {n} Dateien wiederhergestellt. Starte die Anwendung neu, um sie zu übernehmen. |
| `vp_export_pad` | Export {name} | {name} exportieren |
| `vp_export_title` | Export pad | Pad exportieren |
| `vp_exported` | Saved {file}. | {file} gespeichert. |
| `vp_export_err` | Export failed: {err} | Export fehlgeschlagen: {err} |
| `vp_import_pad` | Import pad | Pad importieren |
| `vp_import_title` | Import a pad | Pad importieren |
| `vp_import_err` | This file cannot be imported: {err} | Diese Datei kann nicht importiert werden: {err} |
| `vp_import_facts` | "{name}": keys: {keys}, pages: {pages}, grid {rows} x {cols}, pictures: {pictures}. | "{name}": Tasten: {keys}, Seiten: {pages}, Raster {rows} x {cols}, Bilder: {pictures}. |
| `vp_import_cmds` | {n} keys run a command on your PC (shell or app). | {n} Tasten führen einen Befehl auf deinem PC aus (Shell oder App). |
| `vp_import_nocmds` | No key runs a command. | Keine Taste führt einen Befehl aus. |
| `vp_import_without` | Import without commands | Ohne Befehle importieren |
| `vp_import_without_help` | Those keys keep their picture and text and do nothing. | Diese Tasten behalten Bild und Text und tun nichts. |
| `vp_import_with` | Import with commands | Mit Befehlen importieren |
| `vp_import_with_help` | Only if you trust who made the pad: the commands run on your PC when you press the keys. | Nur wenn du dem Ersteller traust: Die Befehle laufen auf deinem PC, wenn du die Tasten drückst. |
| `vp_import_go` | Import | Importieren |
| `vp_imported` | Imported as "{name}". | Als "{name}" importiert. |
| `vp_imported_stripped` | Imported as "{name}", {n} commands left out. | Als "{name}" importiert, {n} Befehle weggelassen. |
| `phone_only_pc` | Only at the PC | Nur am PC |
| `phone_only_pc_hint` | This page stays on the PC: updates, plugins and remote access are changed there. | Diese Seite bleibt am PC: Updates, Plugins und der Fernzugriff werden dort geändert. |
| `phone_needs_menu` | Not on this phone | Nicht auf diesem Handy |
| `phone_needs_menu_hint` | To use this page here, tick "Phones may use the whole menu" on the PC under Settings > Remote access. | Um diese Seite hier zu nutzen, setze am PC unter Einstellungen > Fernzugriff den Haken bei „Handys dürfen das ganze Menü nutzen“. |
| `phone_back` | Back | Zurück |
| `phone_pads_page` | Pads to press | Pads zum Drücken |
| `phone_menu` | Menu | Menü |
| `phone_upload_failed` | The file could not be sent: {err} | Die Datei konnte nicht gesendet werden: {err} |
| `remote_open_menu` | Menu | Menü |
| `remote_pair_homescreen` | On an iPhone the icon on the home screen keeps its own cookies: pair once more after opening it from there. | Auf dem iPhone hat das Symbol auf dem Home-Bildschirm eigene Cookies: nach dem ersten Öffnen von dort einmal neu koppeln. |
| `rset_allow_menu` | Phones may use the whole menu | Handys dürfen das ganze Menü nutzen |
| `rset_allow_menu_help` | A paired phone can then change every setting of your devices, the same as at this PC. | Ein gekoppeltes Handy kann dann jede Einstellung deiner Geräte ändern, genau wie an diesem PC. |
| `rset_home_screen` | On the home screen: phones install a web app for real only over HTTPS. On an iPhone, "Add to Home Screen" opens the page full screen; it has its own cookies, so the phone pairs once more from the icon. On Android over plain HTTP, Chrome makes a shortcut that opens in the browser. | Auf dem Home-Bildschirm: Handys installieren eine Web-App nur über HTTPS richtig. Auf dem iPhone öffnet „Zum Home-Bildschirm“ die Seite im Vollbild; sie hat eigene Cookies, also koppelt das Handy vom Symbol aus einmal neu. Auf Android legt Chrome über einfaches HTTP eine Verknüpfung an, die im Browser öffnet. |
| `qa_nav` | Quick access | Schnellzugriff |
| `qa_title` | Quick access | Schnellzugriff |
| `qa_empty` | No device is plugged in. Its card shows here when one is. | Kein Gerät angeschlossen. Seine Karte erscheint hier, sobald eines da ist. |
| `qa_profile` | Profile | Profil |
| `qa_effect` | Effect | Effekt |
| `qa_brightness` | Brightness | Helligkeit |
| `qa_lighting` | Lighting brightness | Helligkeit der Beleuchtung |
| `qa_dpi` | DPI stage | DPI-Stufe |
| `qa_page` | Page | Seite |
| `qa_nothing` | Nothing to change here. | Hier gibt es nichts zu ändern. |
| `qa_open` | All settings of {name} | Alle Einstellungen von {name} |
| `search_label` | Search | Suche |
| `search_button` | Search (Ctrl+K) | Suche (Strg+K) |
| `search_placeholder` | Search pages and settings | Seiten und Einstellungen suchen |
| `search_none` | Nothing found. | Nichts gefunden. |
| `search_not_connected` | not connected | nicht verbunden |
| `search_hint` | Up and down to choose, Enter to open, Esc to close. | Pfeiltasten zum Wählen, Enter zum Öffnen, Esc zum Schließen. |
| `dash_title` | Dashboard | Dashboard |
| `dash_edit` | Edit | Bearbeiten |
| `dash_done` | Done | Fertig |
| `dash_close` | Close | Schließen |
| `dash_add` | Add a tile | Kachel hinzufügen |
| `dash_kind_clock` | Clock and date | Uhr und Datum |
| `dash_kind_pc_info` | PC info | PC-Info |
| `dash_kind_now_playing` | Now Playing | Now Playing |
| `dash_kind_pad` | Virtual pad | Virtuelles Pad |
| `dash_pick_pad` | Or a virtual pad | Oder ein virtuelles Pad |
| `dash_no_pads` | There is no virtual pad yet. | Es gibt noch kein virtuelles Pad. |
| `dash_move_earlier` | Move earlier | Nach vorn |
| `dash_move_later` | Move later | Nach hinten |
| `dash_size` | Size {size}, tap to change | Größe {size}, zum Ändern tippen |
| `dash_remove` | Remove this tile | Diese Kachel entfernen |
| `dash_clock_hours` | 12 or 24 hour clock | 12- oder 24-Stunden-Uhr |
| `dash_clock_seconds` | Show seconds | Sekunden anzeigen |
| `dash_empty` | The dashboard is empty. Tap Edit to add tiles. | Das Dashboard ist leer. Tippe auf Bearbeiten, um Kacheln hinzuzufügen. |
| `dash_cpu` | CPU | CPU |
| `dash_gpu` | GPU | GPU |
| `dash_ram` | RAM | RAM |
| `dash_nothing_playing` | Nothing is playing | Es läuft nichts |
| `dash_no_plugin` | Install the Now Playing plugin to see what is playing. | Installiere das Plugin Now Playing, um zu sehen, was läuft. |
| `dash_play` | Play | Wiedergabe |
| `dash_pause` | Pause | Pause |
| `dash_next` | Next track | Nächster Titel |
| `dash_prev` | Previous track | Vorheriger Titel |
| `dash_pad_gone` | This pad was deleted. | Dieses Pad wurde gelöscht. |
| `dash_save_failed` | The dashboard could not be saved: {err} | Das Dashboard ließ sich nicht speichern: {err} |
| `dash_vp_button` | Open the dashboard for a tablet | Dashboard für ein Tablet öffnen |
| `sl_title` | Lighting and power | Beleuchtung und Energie |
| `sl_enable` | Lighting follows the session | Beleuchtung folgt der Sitzung |
| `sl_hint` | Dims or switches off the lighting of your devices while the PC is locked or you are away, and brings it back exactly as it was. | Dimmt oder schaltet die Beleuchtung deiner Geräte aus, solange der PC gesperrt ist oder du weg bist, und stellt sie danach genau wieder her. |
| `sl_lock` | When the PC is locked | Wenn der PC gesperrt ist |
| `sl_idle` | When there is no input | Wenn nichts eingegeben wird |
| `sl_mode_nothing` | Do nothing | Nichts tun |
| `sl_mode_dim` | Dim | Dimmen |
| `sl_mode_off` | Switch off | Ausschalten |
| `sl_percent` | Dim to {pct} % | Auf {pct} % dimmen |
| `sl_minutes` | Minutes without input (0 = never) | Minuten ohne Eingabe (0 = nie) |
| `sl_devices` | Devices | Geräte |
| `sl_dev_everest_max` | Everest Max | Everest Max |
| `sl_dev_everest60` | Everest 60 | Everest 60 |
| `sl_dev_makalu` | Makalu (saves to the mouse's memory on every lock: wears it over time) | Makalu (speichert bei jedem Sperren in den Speicher der Maus: nutzt ihn auf Dauer ab) |
| `sl_dev_macropad` | MacroPad | MacroPad |
| `sl_dev_displaypad` | DisplayPad backlight | DisplayPad-Hintergrundlicht |
| `sl_idle_missing` | The idle time cannot be read on this desktop, so dimming by idle time is not available. | Die Leerlaufzeit lässt sich auf diesem Desktop nicht lesen, darum ist das Dimmen nach Leerlauf nicht möglich. |
| `sl_lock_missing` | The lock state cannot be followed here (gdbus is missing), so dimming on lock is not available. | Die Sperre lässt sich hier nicht verfolgen (gdbus fehlt), darum ist das Dimmen beim Sperren nicht möglich. |
| `sl_state_dimmed` | dimmed | gedimmt |
| `sl_state_left` | left as it is: {why} | bleibt unverändert: {why} |
| `sl_why_not_connected` | not connected | nicht verbunden |
| `sl_why_key_effects` | key effects are saved to the keyboard's memory | Tasteneffekte werden im Speicher der Tastatur abgelegt |
| `sl_why_no_brightness` | this effect has no brightness | dieser Effekt hat keine Helligkeit |
| `sl_why_off` | the lighting is off already | die Beleuchtung ist schon aus |
| `sl_why_no_colours` | no custom colours saved | keine eigenen Farben gespeichert |
| `sl_why_other` | not possible now | gerade nicht möglich |

## System check (system-check.js, set-system.js)

| key | English | German |
|---|---|---|
| `sys_rail` | System | System |
| `sys_title` | Programs | Programme |
| `sys_help` | Some functions use programs of your system. While one is missing, the functions that need it are off. | Manche Funktionen nutzen Programme deines Systems. Fehlt eines, sind die Funktionen, die es brauchen, aus. |
| `sys_ok` | installed | installiert |
| `sys_missing` | not installed | nicht installiert |
| `sys_for` | For: {list} | Für: {list} |
| `sys_used_by` | In use by: {list} | Genutzt von: {list} |
| `sys_install` | Install | Installieren |
| `sys_copy` | Copy | Kopieren |
| `sys_copied` | Command copied | Befehl kopiert |
| `sys_copy_failed` | Could not copy: select the command and copy it | Kopieren ging nicht: den Befehl markieren und kopieren |
| `sys_distro` | Detected: {name} | Erkannt: {name} |
| `sys_err_immutable` | This system is immutable: the app installs nothing here. Run the command yourself and restart the computer if your system asks for it. | Dieses System ist unveränderlich: Die App installiert hier nichts. Den Befehl selbst ausführen und den Rechner neu starten, falls das System das verlangt. |
| `sys_no_pkexec` | pkexec is missing, so the app cannot ask for your password. Run the command in a terminal. | pkexec fehlt, daher kann die App nicht nach dem Passwort fragen. Den Befehl im Terminal ausführen. |
| `sys_unknown_distro` | Unknown distribution: install the program with your package manager. | Unbekannte Distribution: das Programm mit der Paketverwaltung installieren. |
| `sys_err_busy` | An installation is running already. | Es läuft schon eine Installation. |
| `sys_hint_off` | No reminder at start (Settings: reset hints) | Kein Hinweis beim Start (Einstellungen: Hinweise zurücksetzen) |
| `sys_hint_needs` | needs {tool}, not installed | braucht {tool}, nicht installiert |
| `sys_hint_details` | Details | Details |
| `sys_feat_keypress` | Keypress keys | Tastendruck-Tasten |
| `sys_feat_text` | Text keys | Text-Tasten |
| `sys_feat_macro` | Macros | Makros |
| `sys_feat_status_lock` | Caps and Num status keys | Status-Tasten Caps und Num |
| `sys_feat_status_audio` | Mic and speaker status keys | Status-Tasten Mikrofon und Lautsprecher |
| `sys_feat_now_playing` | Now Playing plugin | Plugin Now Playing |
| `sys_feat_open` | URL and folder keys | URL- und Ordner-Tasten |
| `sys_feat_spotify` | Spotify keys | Spotify-Tasten |
| `sys_feat_lock_screen` | Lock screen (lighting, DisplayPad) | Sperrbildschirm (Beleuchtung, DisplayPad) |
| `sys_daemon_title` | ydotool service (Wayland) | ydotool-Dienst (Wayland) |
| `sys_daemon_help` | On Wayland ydotool needs its service ydotoold and access to /dev/uinput. This is a system change, so it is a step of its own. | Unter Wayland braucht ydotool seinen Dienst ydotoold und Zugriff auf /dev/uinput. Das ist eine Änderung am System und darum ein eigener Schritt. |
| `sys_daemon_running` | running | läuft |
| `sys_daemon_stopped` | not running | läuft nicht |
| `sys_daemon_missing` | ydotoold is not installed | ydotoold ist nicht installiert |
| `sys_daemon_no_ydotool` | ydotool is not installed. Without it nothing to set up here. | ydotool ist nicht installiert. Ohne es gibt es hier nichts einzurichten. |
| `sys_daemon_setup` | Set up service | Dienst einrichten |
| `sys_daemon_confirm_title` | Set up a system service? | Systemdienst einrichten? |
| `sys_daemon_confirm` | This changes your system: a udev rule gives the logged-in user access to /dev/uinput (/etc/udev/rules.d/80-basecamp-uinput.rules, one password prompt), and ydotoold starts with every login as your user service basecamp-ydotoold. You can undo both later. | Das ändert dein System: Eine udev-Regel gibt dem angemeldeten Benutzer Zugriff auf /dev/uinput (/etc/udev/rules.d/80-basecamp-uinput.rules, eine Passwortabfrage), und ydotoold startet bei jeder Anmeldung als dein Benutzerdienst basecamp-ydotoold. Beides lässt sich später rückgängig machen. |
| `sys_udev_title` | Device rule (99-mountain.rules) | Geräte-Regel (99-mountain.rules) |
| `sys_udev_current` | installed and current | installiert und aktuell |
| `sys_udev_outdated` | installed but outdated | installiert, aber veraltet |
| `sys_udev_missing` | missing | fehlt |
| `sys_udev_help` | Without it the app cannot talk to the devices. | Ohne sie kann die App die Geräte nicht ansprechen. |
| `sys_udev_update` | Update | Aktualisieren |
| `sys_udev_install_btn` | Install device rule | Geräte-Regel installieren |
| `sys_udev_found` | Found: {paths} | Gefunden: {paths} |
| `sys_udev_shadow` | The rule under /usr/lib belongs to a package and stays as it is. The current rule goes to /etc/udev/rules.d and takes precedence there. | Die Regel unter /usr/lib gehört einem Paket und bleibt unverändert. Die aktuelle Regel kommt nach /etc/udev/rules.d und hat dort Vorrang. |
| `sys_udev_replug` | Device rule installed and applied. If a device is still not found, unplug it and plug it in again. | Geräte-Regel installiert und angewendet. Wird ein Gerät noch nicht erkannt, es ab- und wieder anstecken. |
| `sys_reset_title` | Hints | Hinweise |
| `sys_reset_help` | Brings back the start window for programs you answered with Later or Don't ask again. | Holt das Startfenster für Programme zurück, bei denen du Später oder Nicht mehr fragen gewählt hast. |
| `sys_reset` | Reset hints | Hinweise zurücksetzen |
| `sys_reset_done` | The hints are back. | Die Hinweise sind zurück. |
| `sys_win_title` | Something is missing | Es fehlt etwas |
| `sys_win_intro` | Some things you set up need a program that is not installed: | Einiges, das du eingerichtet hast, braucht ein Programm, das nicht installiert ist: |
| `sys_win_udev_missing` | Device rule (99-mountain.rules) is missing: without it the app cannot talk to the devices | Geräte-Regel (99-mountain.rules) fehlt: ohne sie kann die App die Geräte nicht ansprechen |
| `sys_win_udev_outdated` | Device rule (99-mountain.rules) is outdated: without the current one the app cannot talk to every device | Geräte-Regel (99-mountain.rules) ist veraltet: ohne die aktuelle kann die App nicht alle Geräte ansprechen |
| `sys_win_password` | Your system asks for your password. | Das System fragt nach deinem Passwort. |
| `sys_win_copy_hint` | The app cannot install it here. Run this in a terminal: | Die App kann es hier nicht installieren. Im Terminal ausführen: |
| `sys_win_later` | Later | Später |
| `sys_win_never` | Don't ask again | Nicht mehr fragen |
| `sys_toast_missing` | Key needs {tool}, not installed | Taste braucht {tool}, nicht installiert |
| `sys_toast_open` | Show | Anzeigen |
| `sys_job_running` | Installing (asks for your password) ... | Wird installiert (fragt nach dem Passwort) ... |
| `sys_job_done` | Installed. | Installiert. |
| `sys_job_cancelled` | Installation cancelled. | Installation abgebrochen. |
| `sys_job_failed` | Installation failed: {err} | Installation fehlgeschlagen: {err} |
| `sys_job_daemon_done` | ydotoold is set up and running. | ydotoold ist eingerichtet und läuft. |
| `sys_home_denied_title` | No access to {names} | Kein Zugriff auf {names} |
| `sys_home_denied_help` | The device is plugged in, but the app may not open it. The device rule 99-mountain.rules grants access. | Das Gerät ist angesteckt, aber die App darf es nicht öffnen. Die Geräte-Regel 99-mountain.rules erlaubt den Zugriff. |

| `bugrep_kind_probe` | Makalu Max | Makalu Max |
| `mmx_intro` | We still lack data for the Makalu Max. Help out: | Für die Makalu Max fehlen uns noch Daten. Hilf mit: |
| `mmx_read` | Read out the mouse | Maus auslesen |
| `mmx_read_note` | read only, about 30 seconds | nur lesen, etwa 30 Sekunden |
| `mmx_hide` | Hide | Ausblenden |
| `mmx_running` | Reading the mouse… {pct} % | Die Maus wird ausgelesen… {pct} % |
| `mmx_running_note` | The mouse keeps working. Changes to its settings wait until this is done. | Die Maus funktioniert weiter. Änderungen an ihren Einstellungen warten, bis das fertig ist. |
| `mmx_done` | Done. | Fertig. |
| `mmx_send_now` | Send it now | Jetzt senden |
| `mmx_ready` | A read-out of {date} is ready. | Eine Auslesung vom {date} liegt bereit. |
| `mmx_send` | Send… | Senden… |
| `mmx_again` | Read again | Neu auslesen |
| `mmx_retry` | Try again | Nochmal versuchen |
| `mmx_attach` | Attach Makalu Max data | Makalu-Max-Daten anhängen |
| `mmx_attach_note` | Reads the connected Makalu Max (read only, about 30 seconds) and adds the result to the report. | Liest die verbundene Makalu Max aus (nur lesen, etwa 30 Sekunden) und hängt das Ergebnis an den Bericht an. |
| `mmx_attached` | Makalu Max data attached ({date}). | Makalu-Max-Daten angehängt ({date}). |
| `mmx_send_title` | Send the Makalu Max data | Makalu-Max-Daten senden |
| `mmx_send_intro` | This file goes with the bug report (a ZIP with the logs, your system and your settings without private data). The app sends nothing itself: your mail program or browser opens and you send it. | Diese Datei geht mit dem Fehlerbericht mit (eine ZIP mit den Logs, deinem System und deinen Einstellungen ohne private Angaben). Die App sendet nichts selbst: Dein Mail-Programm oder Browser öffnet sich, und du sendest. |
| `mmx_preview_loading` | Loading the file… | Datei wird geladen… |
| `mmx_send_mail` | Send by e-mail | Per E-Mail senden |
| `mmx_send_github` | On GitHub (issue #115) | Auf GitHub (Issue #115) |
| `mmx_sent_mail` | Your mail program is open with the ZIP attached. Check it and send it. | Dein Mail-Programm ist offen, die ZIP hängt an. Prüfen und senden. |
| `mmx_sent_mailto` | Please attach the file in the folder to the mail: {name} | Bitte die Datei im Ordner an die Mail anhängen: {name} |
| `mmx_sent_github` | Issue #115 and the folder are open. Drag the file {name} into a comment. | Issue #115 und der Ordner sind offen. Zieh die Datei {name} in einen Kommentar. |
| `mmx_send_err` | That did not work: {err} | Das hat nicht geklappt: {err} |
| `mmx_err_not_max` | No Makalu Max is connected. | Keine Makalu Max verbunden. |
| `mmx_err_busy` | The mouse is busy. Try again in a moment. | Die Maus ist beschäftigt. Versuch es gleich noch einmal. |
| `mmx_err_timeout` | Reading took too long and was stopped. The mouse works as before. | Das Auslesen hat zu lange gedauert und wurde abgebrochen. Die Maus funktioniert wie vorher. |
| `mmx_err_permission` | No access to the mouse. Is the udev rule installed? | Kein Zugriff auf die Maus. Ist die udev-Regel installiert? |
| `mmx_err_not_found` | The mouse was not found. Plug it in with its cable. | Die Maus wurde nicht gefunden. Steck sie mit dem Kabel ein. |
| `mmx_err_failed` | Reading failed: {err} | Das Auslesen ist fehlgeschlagen: {err} |

| `action_type_openrgb` | PC lighting (OpenRGB) | PC-Beleuchtung (OpenRGB) |
| `action_type_openrgb_hint` | Controls the PC's other RGB lighting (mainboard, RAM, fans) through OpenRGB: load a profile, set a colour or a mode, switch it off and on. OpenRGB must run with its SDK server on. | Steuert die übrige RGB-Beleuchtung des PCs (Mainboard, RAM, Lüfter) über OpenRGB: Profil laden, Farbe oder Modus setzen, aus- und einschalten. OpenRGB muss mit eingeschaltetem SDK-Server laufen. |
| `macro_step_openrgb` | PC lighting (OpenRGB) | PC-Beleuchtung (OpenRGB) |
| `orgb_op` | Action | Aktion |
| `orgb_op_load_profile` | Load a profile | Profil laden |
| `orgb_op_cycle_profiles` | Cycle through profiles | Profile der Reihe nach laden |
| `orgb_op_set_color` | Set a colour | Farbe setzen |
| `orgb_op_set_mode` | Set a mode | Modus setzen |
| `orgb_op_off` | Switch off | Ausschalten |
| `orgb_op_on` | Switch back on | Wieder einschalten |
| `orgb_profile` | Profile | Profil |
| `orgb_profiles` | Profiles, one per line | Profile, eines pro Zeile |
| `orgb_add_profile` | Add a profile ... | Profil hinzufügen ... |
| `orgb_color` | Colour | Farbe |
| `orgb_use_color` | Set a colour with the mode | Farbe mit dem Modus setzen |
| `orgb_target` | Target | Ziel |
| `orgb_target_all` | All devices | Alle Geräte |
| `orgb_device` | Device | Gerät |
| `orgb_zone` | Zone | Zone |
| `orgb_zone_all` | Whole device | Ganzes Gerät |
| `orgb_mode` | Mode | Modus |
| `orgb_saved` | {name} (saved, not in the list) | {name} (gespeichert, nicht in der Liste) |
| `orgb_load` | Load from OpenRGB | Aus OpenRGB laden |
| `orgb_loading` | Loading ... | Lade ... |
| `orgb_loaded` | {devices} devices and {profiles} profiles loaded. | {devices} Geräte und {profiles} Profile geladen. |
| `orgb_no_profiles` | This OpenRGB is too old to list profiles (SDK protocol 2 is needed). | Dieses OpenRGB ist zu alt für Profile (SDK-Protokoll 2 ist nötig). |
| `orgb_failed` | {err} The saved value is kept. | {err} Der gespeicherte Wert bleibt erhalten. |
| `orgb_help` | Needs OpenRGB on this PC with its SDK server on (host and port: Settings, General). Untick the Mountain devices in OpenRGB, so the two programs do not fight over them. A red flash of the key means: OpenRGB is not reachable or the device is gone. | Braucht OpenRGB auf diesem PC mit eingeschaltetem SDK-Server (Host und Port: Einstellungen, Allgemein). Entferne in OpenRGB die Haken bei den Mountain-Geräten, damit sich die beiden Programme nicht um sie streiten. Rotes Blinken der Taste heißt: OpenRGB ist nicht erreichbar oder das Gerät fehlt. |
| `orgb_title` | PC lighting (OpenRGB) | PC-Beleuchtung (OpenRGB) |
| `orgb_settings_help` | Keys can control the other RGB lighting of this PC through OpenRGB. In OpenRGB open the SDK Server tab and click Start Server (or start OpenRGB with --server). Then untick the Mountain devices (keyboard, mouse, DisplayPad) in OpenRGB, so the two programs do not fight over them. | Tasten können die übrige RGB-Beleuchtung dieses PCs über OpenRGB steuern. Öffne in OpenRGB den Reiter SDK-Server und klicke auf Server starten (oder starte OpenRGB mit --server). Entferne dann in OpenRGB die Haken bei den Mountain-Geräten (Tastatur, Maus, DisplayPad), damit sich die beiden Programme nicht um sie streiten. |
| `orgb_host` | Host | Host |
| `orgb_port` | Port | Port |
| `orgb_test` | Test connection | Verbindung testen |
| `orgb_testing` | Testing ... | Teste ... |
| `orgb_test_ok` | Connected: SDK protocol {protocol}, {devices} devices. | Verbunden: SDK-Protokoll {protocol}, {devices} Geräte. |
| `sl_dev_openrgb` | PC lighting through OpenRGB: dim or switch off too | PC-Beleuchtung über OpenRGB mitdimmen/ausschalten |
| `sys_feat_openrgb` | OpenRGB keys and PC lighting | OpenRGB-Tasten und PC-Beleuchtung |
| `sys_orgb_get` | There is no package for this system. Get OpenRGB from openrgb.org or from Flathub (org.openrgb.OpenRGB). | Für dieses System gibt es kein Paket. OpenRGB gibt es auf openrgb.org und auf Flathub (org.openrgb.OpenRGB). |
| `sys_orgb_server` | OpenRGB is installed, but its SDK server is not reachable on {where}. In OpenRGB open the SDK Server tab and click Start Server, or start OpenRGB with --server. | OpenRGB ist installiert, aber der SDK-Server ist unter {where} nicht erreichbar. Öffne in OpenRGB den Reiter SDK-Server und klicke auf Server starten, oder starte OpenRGB mit --server. |
| `sys_missing_server` | Server not reachable | Server nicht erreichbar |
| `sys_hint_server` | needs the SDK server of OpenRGB, not reachable | braucht den SDK-Server von OpenRGB, nicht erreichbar |
| `sys_err_no_package` | There is no package for this system. Get OpenRGB from openrgb.org or Flathub. | Für dieses System gibt es kein Paket. OpenRGB gibt es auf openrgb.org und auf Flathub. |
| `tpl_pc_rgb` | PC-RGB | PC-RGB |
| `tpl_pc_rgb_desc` | Two profile keys, all off and on, and a few colours for the PC lighting (OpenRGB). | Zwei Profil-Tasten, alles aus und an und ein paar Farben für die PC-Beleuchtung (OpenRGB). |
| `tpl_rgb_p1` | Profile 1 | Profil 1 |
| `tpl_rgb_p2` | Profile 2 | Profil 2 |
| `tpl_rgb_off` | All off | Alles aus |
| `tpl_rgb_on` | All on | Alles an |
| `tpl_rgb_red` | Red | Rot |
| `tpl_rgb_green` | Green | Grün |
| `tpl_rgb_blue` | Blue | Blau |
| `tpl_rgb_white` | White | Weiß |

## Companion (set-companion.js, dp-keys.js, vp-pads.js, set-system.js)

| key | English | German |
|---|---|---|
| `comp_title` | Bitfocus Companion | Bitfocus Companion |
| `comp_help` | Alpenglow shows DisplayPad pages and virtual pads in Bitfocus Companion as button surfaces of their own, through Companion's Satellite API (on by default, port 16622). Give a page to Companion on its page under Key binding, a virtual pad under its bar. | Alpenglow zeigt DisplayPad-Seiten und virtuelle Pads in Bitfocus Companion als eigene Tastenfelder an, über die Satellite-API von Companion (standardmäßig an, Port 16622). Eine Seite gibst du Companion unter Tastenbelegung bei der Seite, ein virtuelles Pad unter seiner Leiste. |
| `comp_enable` | Connect to Companion | Mit Companion verbinden |
| `comp_host` | Host | Host |
| `comp_port` | Port | Port |
| `comp_brightness` | Companion may set the brightness | Companion darf die Helligkeit setzen |
| `comp_brightness_help` | Only while its page is on the DisplayPad; it is not stored. | Nur solange seine Seite auf dem DisplayPad ist; sie wird nicht gespeichert. |
| `comp_long_press` | Hold key 1 for 2 seconds to leave a Companion page | Taste 1 zwei Sekunden halten verlässt eine Companion-Seite |
| `comp_long_press_help` | Companion's buttons cannot switch Alpenglow pages. Without this, a page key on another page or the page's timeout leaves it. | Die Tasten von Companion können keine Alpenglow-Seiten wechseln. Ohne dies verlässt man die Seite über eine Seitentaste auf einer anderen Seite oder die Zeitschaltung der Seite. |
| `comp_save` | Save | Speichern |
| `comp_test` | Test connection | Verbindung testen |
| `comp_testing` | Asking Companion… | Frage Companion… |
| `comp_test_ok` | Companion {ver} answers (Satellite API {api}). | Companion {ver} antwortet (Satellite-API {api}). |
| `comp_test_fail` | No answer from Companion on {host}:{port}: {err} | Keine Antwort von Companion auf {host}:{port}: {err} |
| `comp_err_refused` | nothing listens on this port. Is Companion running, with the Satellite API on? | auf diesem Port hört niemand. Läuft Companion, ist die Satellite-API an? |
| `comp_err_timeout` | no answer in time. | keine Antwort in der Zeit. |
| `comp_err_unreachable` | the computer cannot be reached. | der Rechner ist nicht erreichbar. |
| `comp_err_no_begin` | something answers, but not Companion's Satellite API. | dort antwortet etwas, aber nicht die Satellite-API von Companion. |
| `comp_status_off` | Off | Aus |
| `comp_status_connecting` | Connecting… | Verbinde… |
| `comp_status_connected` | Connected to Companion {ver} | Mit Companion {ver} verbunden |
| `comp_status_unreachable` | Companion not reachable, trying again | Companion nicht erreichbar, neuer Versuch läuft |
| `comp_status_disconnected` | Connection lost, trying again | Verbindung verloren, neuer Versuch läuft |
| `comp_status_error` | No connection ({msg}), trying again | Keine Verbindung ({msg}), neuer Versuch läuft |
| `comp_bad_host` | Enter a host name or IP address (no http://, no port). | Bitte einen Hostnamen oder eine IP-Adresse eingeben (ohne http://, ohne Port). |
| `comp_bad_port` | The port is a number from 1 to 65535. | Der Port ist eine Zahl von 1 bis 65535. |
| `comp_devices` | In Companion | In Companion |
| `comp_devices_none` | No page and no virtual pad belongs to Companion yet. | Noch gehört Companion keine Seite und kein virtuelles Pad. |
| `comp_dev_ok` | added | angemeldet |
| `comp_dev_wait` | waiting for Companion | wartet auf Companion |
| `comp_dev_error` | refused: {msg} | abgelehnt: {msg} |
| `comp_give_page` | This page belongs to Companion | Diese Seite gehört Companion |
| `comp_give_pad` | This pad belongs to Companion | Dieses Pad gehört Companion |
| `comp_owned` | This page belongs to Companion | Diese Seite gehört Companion |
| `comp_owned_help` | Companion draws its keys and gets their presses; the keys' own actions rest until you take the page back. Leave it with a page key on another page, the page's timeout, or by holding key 1 for 2 seconds (Settings, Companion). | Companion zeichnet ihre Tasten und bekommt ihre Tastendrücke; die eigenen Aktionen der Tasten ruhen, bis du die Seite zurücknimmst. Verlassen: über eine Seitentaste auf einer anderen Seite, die Zeitschaltung der Seite oder Taste 1 zwei Sekunden halten (Einstellungen, Companion). |
| `mp_grid_hint` | Click a key to edit it, right-click clears it | Taste anklicken zum Bearbeiten, Rechtsklick leert sie |
| `comp_owned_pad` | This pad belongs to Companion | Dieses Pad gehört Companion |
| `comp_owned_pad_help` | Companion draws its keys and gets a tap for every press; the keys' own actions rest until you take the pad back. | Companion zeichnet seine Tasten und bekommt bei jedem Druck ein Antippen; die eigenen Aktionen der Tasten ruhen, bis du das Pad zurücknimmst. |
| `companion_not_connected` | Companion not connected | Companion nicht verbunden |
| `sys_service_unused` | not in use | nicht in Gebrauch |
| `sys_service_ok` | reachable | erreichbar |
| `sys_service_missing` | not reachable | nicht erreichbar |
| `sys_companion_for` | DisplayPad pages and virtual pads given to Companion | DisplayPad-Seiten und virtuelle Pads, die Companion gehören |
| `sys_companion_hint` | Nothing answers on Companion's host and port. Install Bitfocus Companion from bitfocus.io or Flathub, start it and leave its Satellite API on (it is on by default, port 16622). | Auf Host und Port von Companion antwortet nichts. Bitfocus Companion von bitfocus.io oder Flathub installieren, starten und die Satellite-API anlassen (sie ist standardmäßig an, Port 16622). |
| `scn_rail` | Scenes | Szenen |
| `scn_title` | Scenes | Szenen |
| `scn_new` | New scene | Neue Szene |
| `scn_name` | Name | Name |
| `scn_duplicate` | Duplicate | Duplizieren |
| `scn_delete` | Delete | Löschen |
| `scn_delete_q` | Delete the scene "{name}"? Its schedule entries go with it. | Szene "{name}" löschen? Ihre Zeitplan-Einträge werden mit gelöscht. |
| `scn_discard` | The scene has changes that are not saved. Leave them? | Die Szene hat ungespeicherte Änderungen. Verwerfen? |
| `scn_discard_ok` | Discard | Verwerfen |
| `scn_none` | No scenes yet. Make one with the button above. | Noch keine Szenen. Lege oben eine neue an. |
| `scn_pick` | Pick a scene on the left, or make a new one. | Wähle links eine Szene oder lege eine neue an. |
| `scn_summary` | {n} items | {n} Einträge |
| `scn_help` | A scene sets the lighting of several devices at once, and can switch their profiles. A device set to "Unchanged" is left as it is. A device that is not connected is skipped. | Eine Szene stellt die Beleuchtung mehrerer Geräte auf einmal ein und kann ihre Profile umschalten. Ein Gerät auf "Unverändert" bleibt, wie es ist. Ein Gerät, das nicht angeschlossen ist, wird übersprungen. |
| `scn_devices` | Devices | Geräte |
| `scn_pc` | PC lighting (OpenRGB) | PC-Beleuchtung (OpenRGB) |
| `scn_mode` | What the scene does | Was die Szene tut |
| `scn_mode_keep` | Unchanged | Unverändert |
| `scn_mode_off` | Off | Aus |
| `scn_mode_color` | One colour | Eine Farbe |
| `scn_mode_light` | Captured | Aufgenommen |
| `scn_mode_bright` | Brightness | Helligkeit |
| `scn_mode_profile` | Profile | Profil |
| `scn_bright` | Brightness in percent | Helligkeit in Prozent |
| `scn_captured` | Captured: {effect} | Aufgenommen: {effect} |
| `scn_orgb_profile` | Name of the OpenRGB profile | Name des OpenRGB-Profils |
| `scn_absent` | not connected | nicht angeschlossen |
| `scn_no_profiles` | This device has no profiles to pick. | Dieses Gerät hat keine Profile zur Auswahl. |
| `scn_capture` | Capture current | Aktuelle aufnehmen |
| `scn_capture_help` | Capture stores the lighting every connected device has now. Single key colours (a custom lighting) and the PC lighting through OpenRGB cannot be read back: set those by hand. | Aufnehmen speichert die Beleuchtung, die jedes angeschlossene Gerät gerade hat. Einzelne Tastenfarben (eigene Beleuchtung) und die PC-Beleuchtung über OpenRGB lassen sich nicht auslesen: Die stellst du von Hand ein. |
| `scn_captured_ok` | Captured: {n} devices | Aufgenommen: {n} Geräte |
| `scn_capture_skipped` | Not captured: {names} | Nicht aufgenommen: {names} |
| `scn_save` | Save | Speichern |
| `scn_apply` | Apply now | Jetzt anwenden |
| `scn_applied` | Scene applied: {n} items | Szene angewendet: {n} Einträge |
| `scn_missing` | Not connected, skipped: {names} | Nicht angeschlossen, übersprungen: {names} |
| `scn_failed` | Failed: {names} | Fehlgeschlagen: {names} |
| `scn_deferred` | The PC is locked or dimmed. The scene is applied when it wakes. | Der PC ist gesperrt oder gedimmt. Die Szene wird danach angewendet. |
| `scn_pending` | Waiting for the unlock: {name} | Wartet auf das Entsperren: {name} |
| `scn_sched` | Schedule | Zeitplan |
| `scn_sched_help` | Applies a scene at a time, or at sunrise or sunset. It runs while Alpenglow is running. | Wendet eine Szene zu einer Uhrzeit oder bei Sonnenaufgang oder -untergang an. Es läuft, solange Alpenglow läuft. |
| `scn_sched_none` | No entries yet. | Noch keine Einträge. |
| `scn_add_entry` | Add entry | Eintrag hinzufügen |
| `scn_entry_enabled` | Entry is on | Eintrag ist an |
| `scn_entry_scene` | Scene | Szene |
| `scn_kind` | When | Wann |
| `scn_kind_time` | At a time | Zu einer Uhrzeit |
| `scn_kind_sunrise` | At sunrise | Bei Sonnenaufgang |
| `scn_kind_sunset` | At sunset | Bei Sonnenuntergang |
| `scn_time` | Time | Uhrzeit |
| `scn_offset` | Minutes after (negative: before) | Minuten danach (negativ: davor) |
| `scn_min` | min | Min. |
| `scn_days` | Days | Tage |
| `scn_day_0` | Mon | Mo |
| `scn_day_1` | Tue | Di |
| `scn_day_2` | Wed | Mi |
| `scn_day_3` | Thu | Do |
| `scn_day_4` | Fri | Fr |
| `scn_day_5` | Sat | Sa |
| `scn_day_6` | Sun | So |
| `scn_next` | Next: {when} | Nächster Lauf: {when} |
| `scn_needs_loc` | Sunrise and sunset need your location (below). | Sonnenaufgang und -untergang brauchen deinen Standort (unten). |
| `scn_loc` | Location | Standort |
| `scn_lat` | Latitude | Breitengrad |
| `scn_lon` | Longitude | Längengrad |
| `scn_loc_help` | Degrees, north and east are positive, for example 52.52 and 13.40 for Berlin. Used only to work out sunrise and sunset on this PC; nothing is sent anywhere. | Grad, Nord und Ost sind positiv, zum Beispiel 52,52 und 13,40 für Berlin. Wird nur gebraucht, um Sonnenaufgang und -untergang auf diesem PC auszurechnen; es wird nichts gesendet. |
| `scn_bad_coord` | Latitude is -90 to 90, longitude -180 to 180. | Der Breitengrad geht von -90 bis 90, der Längengrad von -180 bis 180. |
| `scn_catchup` | Catch up at start | Beim Start nachholen |
| `scn_catchup_help` | When Alpenglow starts or the PC wakes after the time of an entry today, apply the latest missed one once. Off: only an entry within 5 minutes of its time runs. | Wenn Alpenglow startet oder der PC aufwacht, nachdem die Zeit eines Eintrags heute vorbei ist, wird der letzte verpasste einmal angewendet. Aus: Nur ein Eintrag, dessen Zeit höchstens 5 Minuten zurückliegt, läuft. |
| `scn_sched_save` | Save schedule | Zeitplan speichern |
| `action_type_scene` | Scene | Szene |
| `action_type_scene_hint` | Applies a scene (the lighting of your devices and their profiles) when the key is pressed. | Wendet beim Tastendruck eine Szene an (Beleuchtung und Profile deiner Geräte). |
| `action_type_audio_output` | Sound output | Audio-Ausgang |
| `action_type_audio_output_hint` | Switches where the sound goes when the key is pressed: to one output, or to the next of several. | Schaltet beim Drücken um, wo der Ton herauskommt: auf einen Ausgang oder zum nächsten von mehreren. |
| `action_type_media` | Media | Medien |
| `action_type_media_hint` | Controls what is playing (browser, Spotify, any player) and the volume: pick what the key does. | Steuert, was gerade läuft (Browser, Spotify, jeder Player), und die Lautstärke: wähl aus, was die Taste tut. |
| `media_op_play_pause` | Play / Pause | Play / Pause |
| `media_op_next` | Next track | Nächster Titel |
| `media_op_previous` | Previous track | Vorheriger Titel |
| `media_op_volume_up` | Volume up | Lauter |
| `media_op_volume_down` | Volume down | Leiser |
| `media_op_volume_mute` | Mute on / off | Stumm an / aus |
| `macro_step_audio_output` | Sound output | Audio-Ausgang |
| `audio_key_mode` | What the key does | Was die Taste tut |
| `audio_key_mode_set` | Switch to one output | Auf einen Ausgang schalten |
| `audio_key_mode_cycle` | Go to the next output | Zum nächsten Ausgang wechseln |
| `audio_key_output` | Output | Ausgang |
| `audio_key_outputs` | Outputs to go through (none ticked: all) | Ausgänge zum Durchschalten (keiner angehakt: alle) |
| `audio_key_missing` | {name} (not plugged in) | {name} (nicht eingesteckt) |
| `audio_key_none` | No sound outputs found. Is pactl installed? | Keine Audio-Ausgänge gefunden. Ist pactl installiert? |
| `audio_key_windows` | Not available on Windows yet. | Unter Windows noch nicht verfügbar. |
| `audio_key_help` | What is playing moves along to the new output. | Was gerade läuft, wandert mit auf den neuen Ausgang. |
| `macro_step_scene` | Scene | Szene |
| `scene_key_scene` | Scene | Szene |
| `scene_key_missing` | {name} (missing) | {name} (fehlt) |
| `scene_key_none` | There are no scenes yet. Make one under Settings, Scenes. | Es gibt noch keine Szenen. Lege eine unter Einstellungen, Szenen an. |
| `scene_key_help` | A red flash on the key means the scene no longer exists. A scene applied while the PC is locked waits for the unlock. | Ein rotes Blinken der Taste heißt: Die Szene gibt es nicht mehr. Eine Szene, die bei gesperrtem PC angewendet wird, wartet auf das Entsperren. |
| `qa_scenes` | Scenes | Szenen |

## Home Assistant (set-homeassistant.js, set-system.js, core/homeassistant.py)

| key | English | German |
|---|---|---|
| `ha_title` | Home Assistant | Home Assistant |
| `ha_help` | Alpenglow shows your devices in Home Assistant through an MQTT broker (for example the Mosquitto add-on) and MQTT discovery: the lighting, the active profile, the scenes, whether a device is connected and whether the PC is locked. Turn on the MQTT integration in Home Assistant; the devices then appear by themselves. | Alpenglow zeigt deine Geräte in Home Assistant über einen MQTT-Broker (zum Beispiel das Mosquitto-Add-on) und MQTT-Discovery: die Beleuchtung, das aktive Profil, die Szenen, ob ein Gerät verbunden ist und ob der PC gesperrt ist. Schalte in Home Assistant die MQTT-Integration ein; die Geräte erscheinen dann von selbst. |
| `ha_enable` | Connect to Home Assistant (MQTT) | Mit Home Assistant verbinden (MQTT) |
| `ha_host` | Broker | Broker |
| `ha_port` | Port | Port |
| `ha_user` | User name | Benutzername |
| `ha_password` | Password | Passwort |
| `ha_password_help` | Kept on this PC only; a phone never sees it. Leave it empty to keep the saved one (only while broker, port and user name stay). | Bleibt nur auf diesem PC; ein Handy sieht es nie. Leer lassen, um das gespeicherte zu behalten (nur solange Broker, Port und Benutzername gleich bleiben). |
| `ha_tls` | TLS (encrypted, usually port 8883) | TLS (verschlüsselt, meist Port 8883) |
| `ha_tls_insecure` | Self-signed certificate: do not verify | Selbstsigniertes Zertifikat: nicht prüfen |
| `ha_tls_insecure_help` | Only for a broker in your own network with a certificate you made yourself. Anyone in between could read along. | Nur für einen Broker im eigenen Netz mit einem selbst erstellten Zertifikat. Wer dazwischen sitzt, könnte mitlesen. |
| `ha_prefix` | Discovery prefix | Discovery-Präfix |
| `ha_base` | Base topic | Basis-Topic |
| `ha_base_help` | This PC's topics start with {base}/. Change it when two PCs have the same name. | Die Topics dieses PCs beginnen mit {base}/. Ändere es, wenn zwei PCs denselben Namen haben. |
| `ha_save` | Save | Speichern |
| `ha_test` | Test connection | Verbindung testen |
| `ha_testing` | Testing ... | Teste ... |
| `ha_test_ok` | The broker answered and accepted the login. | Der Broker hat geantwortet und die Anmeldung angenommen. |
| `ha_test_fail` | No connection to {host}:{port}: {err} | Keine Verbindung zu {host}:{port}: {err} |
| `ha_err_refused` | nothing answers on this port | auf diesem Port antwortet nichts |
| `ha_err_timeout` | no answer in time | keine Antwort in der Zeit |
| `ha_err_unreachable` | the address cannot be reached | die Adresse ist nicht erreichbar |
| `ha_err_login` | user name or password wrong, or not allowed | Benutzername oder Passwort falsch, oder nicht erlaubt |
| `ha_err_tls` | TLS failed (the certificate?) | TLS fehlgeschlagen (das Zertifikat?) |
| `ha_err_protocol` | this is not an MQTT broker | das ist kein MQTT-Broker |
| `ha_status_off` | Off | Aus |
| `ha_status_connecting` | Connecting ... | Verbinde ... |
| `ha_status_connected` | Connected: {n} entities in Home Assistant | Verbunden: {n} Entitäten in Home Assistant |
| `ha_status_refused` | The broker refused the login | Der Broker hat die Anmeldung abgelehnt |
| `ha_status_unreachable` | Broker not reachable, trying again | Broker nicht erreichbar, neuer Versuch läuft |
| `ha_status_disconnected` | Connection lost, trying again | Verbindung verloren, neuer Versuch läuft |
| `ha_status_error` | Error: {msg} | Fehler: {msg} |
| `ha_bad_host` | Enter the broker's host name or IP address. | Gib den Hostnamen oder die IP-Adresse des Brokers ein. |
| `ha_bad_port` | The port must be 1 to 65535. | Der Port muss zwischen 1 und 65535 liegen. |
| `ha_bad_topic` | Only letters, digits, _ and -, levels split by /. | Nur Buchstaben, Ziffern, _ und -, Ebenen mit / getrennt. |
| `ha_safe` | Home Assistant can switch the lighting (on, off, brightness, colour, effect), the active profile and scenes, nothing else: no commands, macros, keys or settings. Per-key colours are never written from it. | Home Assistant kann die Beleuchtung (an, aus, Helligkeit, Farbe, Effekt), das aktive Profil und Szenen schalten, sonst nichts: keine Befehle, Makros, Tasten oder Einstellungen. Farben pro Taste werden von dort nie geschrieben. |
| `ha_ent_profile` | Profile | Profil |
| `ha_ent_locked` | PC locked | PC gesperrt |
| `ha_ent_connected` | Connected | Verbunden |
| `sys_homeassistant_for` | Home Assistant: lighting, profiles and scenes | Home Assistant: Beleuchtung, Profile und Szenen |
| `sys_homeassistant_hint` | The MQTT broker does not answer or refused the login. See Settings, Home Assistant. | Der MQTT-Broker antwortet nicht oder hat die Anmeldung abgelehnt. Siehe Einstellungen, Home Assistant. |

| `fx_rail` | Light effects | Licht-Effekte |
| `dfp_session_rail` | Session light | Sitzungslicht |
| `dfp_rule_blinks` | {name} blinks for this rule | {name} blinkt bei dieser Regel |
| `dfp_rules_edit` | Add, change and delete rules under All devices. | Regeln anlegen, ändern und löschen geht unter Alle Geräte. |
| `dfp_takes_part` | {name} takes part | {name} macht mit |
| `dfp_makalu_flash` | The Makalu saves to its memory at every lock, which wears it out over time. | Die Makalu speichert bei jedem Sperren in ihren Speicher und nutzt ihn so auf Dauer ab. |
| `dfp_music_not_here` | The {name} is too slow for the music and does not take part. | Die {name} ist für die Musik zu langsam und macht nicht mit. |
| `dfp_shared_note` | Only “{name} takes part” is about this device. Every other setting here applies to all devices. | Nur „{name} macht mit“ betrifft dieses Gerät. Alle anderen Einstellungen hier gelten für alle Geräte. |
| `dfp_shared_note_fx` | Settings with “{name}” in their name are about this device only. Every other setting here applies to all devices. | Einstellungen mit „{name}“ im Namen betreffen nur dieses Gerät. Alle anderen Einstellungen hier gelten für alle Geräte. |
| `dfp_all_devices` | All devices | Alle Geräte |
| `fx_notify_title` | Notifications make the lighting blink | Benachrichtigungen lassen das Licht blinken |
| `fx_notify_help` | When an app shows a notification, the lighting blinks in the colour of its rule. Only the app name and the urgency are read, never the subject or the text. | Zeigt eine App eine Benachrichtigung, blinkt die Beleuchtung in der Farbe ihrer Regel. Gelesen werden nur der App-Name und die Dringlichkeit, nie Betreff oder Text. |
| `fx_notify_enable` | Blink on notifications | Bei Benachrichtigungen blinken |
| `fx_watch_off` | Not reading notifications | Liest keine Benachrichtigungen |
| `fx_watch_connecting` | Connecting to the desktop | Verbinde mit dem Desktop |
| `fx_watch_watching` | Notifications are noticed | Benachrichtigungen werden bemerkt |
| `fx_watch_refused` | The desktop does not let the app read notifications | Der Desktop lässt das Mitlesen nicht zu |
| `fx_watch_unavailable` | No session bus found: notifications cannot be noticed | Kein Sitzungsbus gefunden: Benachrichtigungen werden nicht bemerkt |
| `fx_watch_unsupported` | Windows does not let this app read notifications | Windows lässt diese App keine Benachrichtigungen mitlesen |
| `fx_dnd` | Respect the desktop's "Do not disturb" | „Nicht stören“ des Desktops beachten |
| `fx_quiet` | Quiet hours | Ruhezeit |
| `fx_quiet_from` | From | Von |
| `fx_quiet_to` | To | Bis |
| `fx_rules` | Rules | Regeln |
| `fx_rules_none` | No rule yet: nothing blinks. | Noch keine Regel: Nichts blinkt. |
| `fx_rule_n` | Rule {n} | Regel {n} |
| `fx_rule_add` | Add rule | Regel hinzufügen |
| `fx_rule_delete` | Delete rule | Regel löschen |
| `fx_app` | App (as the notification names it) | App (wie die Benachrichtigung sie nennt) |
| `fx_app_ph` | e.g. Thunderbird, * for every app | z. B. Thunderbird, * für jede App |
| `fx_any_app` | Every app | Jede App |
| `fx_no_app` | No app chosen | Keine App gewählt |
| `fx_color` | Colour | Farbe |
| `fx_pattern` | Pattern | Muster |
| `fx_pattern_blink2` | 2 short blinks | 2 kurze Blinker |
| `fx_pattern_pulse3` | Pulse for 3 s | 3 s pulsieren |
| `fx_urgency` | Urgency | Dringlichkeit |
| `fx_urgency_any` | Every notification | Jede Benachrichtigung |
| `fx_urgency_critical` | Only urgent ones | Nur dringende |
| `fx_devices` | Devices | Geräte |
| `fx_dev_openrgb` | PC lighting (OpenRGB) | PC-Beleuchtung (OpenRGB) |
| `fx_test` | Try | Ausprobieren |
| `fx_test_locked` | Not now: the PC is locked or its lighting is dimmed. | Gerade nicht: Der PC ist gesperrt oder das Licht gedimmt. |
| `fx_seen` | Apps seen since the start: {apps} | Seit dem Start gesehene Apps: {apps} |
| `fx_seen_none` | App names appear here once an app has shown a notification while this is on. | App-Namen erscheinen hier, sobald eine App bei eingeschalteter Funktion eine Benachrichtigung gezeigt hat. |
| `fx_notify_devices_note` | Only live writes, nothing is saved to a device. The Makalu is left out: it saves every lighting change in its memory. The Everest Max and the Everest 60 need about a second per change and blink more slowly. The DisplayPad has no colours: its light goes dark briefly. Nothing blinks while the PC is locked. | Nur Live-Befehle, nichts wird im Gerät gespeichert. Die Makalu ist nicht dabei: Sie speichert jede Lichtänderung in ihrem Speicher. Everest Max und Everest 60 brauchen etwa eine Sekunde pro Änderung und blinken langsamer. Das DisplayPad hat keine Farben: Sein Licht wird kurz dunkel. Bei gesperrtem PC blinkt nichts. |
| `fx_music_title` | Lighting follows the music | Licht folgt der Musik |
| `fx_music_help` | The lighting pulses with what the PC plays. The level comes from the chosen sound source, normally what the PC is playing now; nothing is recorded or saved. | Die Beleuchtung pulsiert mit dem, was der PC abspielt. Der Pegel kommt aus der gewählten Tonquelle, normalerweise dem, was der PC gerade abspielt; nichts wird aufgenommen oder gespeichert. |
| `fx_music_enable` | Lighting follows the music | Licht folgt der Musik |
| `fx_music_off` | Off | Aus |
| `fx_music_playing` | Music is playing | Musik läuft |
| `fx_music_silent` | Silent: the lighting is as always | Still: Das Licht ist wie immer |
| `fx_music_paused` | Paused: the PC is locked or its lighting is dimmed | Pausiert: Der PC ist gesperrt oder das Licht gedimmt |
| `fx_music_no_tool` | The program that reads the sound level is missing (Settings, System) | Das Programm zum Lesen des Pegels fehlt (Einstellungen, System) |
| `fx_music_failed` | The level cannot be read ({tool}) | Der Pegel lässt sich nicht lesen ({tool}) |
| `fx_mode` | Effect (all devices) | Effekt (alle Geräte) |
| `fx_mode_brightness` | Brightness pulses | Helligkeit pulsiert |
| `fx_mode_color` | Colour from quiet to loud | Farbe von ruhig nach laut |
| `fx_sensitivity` | Swing | Ausschlag |
| `fx_color_quiet` | Colour when quiet | Farbe ruhig |
| `fx_color_loud` | Colour when loud | Farbe laut |
| `fx_music_devices_note` | The Everest Max follows the music through its live stream (nothing is saved to the keyboard). The Everest 60 is too slow for the music (every picture would be a controller run of its own); the Makalu saves every change in its memory. The effect stops by itself after a few seconds of silence. | Die Everest Max folgt der Musik über ihren Live-Farbstrom (nichts wird in der Tastatur gespeichert). Die Everest 60 ist für Musik zu langsam (jedes Bild wäre ein eigener Controller-Lauf); die Makalu speichert jede Änderung in ihrem Speicher. Nach einigen Sekunden Stille hört der Effekt von selbst auf. |
| `fx_music_displaypad_color` | The DisplayPad has no colours and stays as it is with this effect. | Das DisplayPad hat keine Farben und bleibt bei diesem Effekt, wie es ist. |
| `fx_state_left` | left out ({why}) | nicht dabei ({why}) |
| `fx_why_not_connected` | not connected | nicht verbunden |
| `fx_why_key_effects` | key effects, the keyboard saves those | Tasteneffekte, die die Tastatur speichert |
| `fx_why_no_lighting` | no lighting set in the app yet | noch keine Beleuchtung in der App eingestellt |
| `fx_why_off` | its lighting is off | Licht ist aus |
| `fx_why_no_brightness` | this effect has no brightness | dieser Effekt hat keine Helligkeit |
| `fx_why_backlight_off` | its backlight is off | Hintergrundlicht ist aus |
| `fx_why_openrgb` | OpenRGB is not reachable | OpenRGB nicht erreichbar |
| `fx_why_no_stream` | the live stream is off or not possible | der Live-Farbstrom ist aus oder nicht möglich |
| `fx_why_other` | not possible | nicht möglich |
| `fx_source` | Sound source | Tonquelle |
| `fx_source_default` | What the PC is playing now (default) | Was der PC gerade abspielt (Standard) |
| `fx_source_outputs` | Outputs | Ausgänge |
| `fx_source_inputs` | Inputs (microphones) | Eingänge (Mikrofone) |
| `fx_source_gone` | {name} (not there) | {name} (nicht da) |
| `fx_source_rescan` | Read again | Neu einlesen |
| `fx_source_missing` | The sound source is not there, the default is used | Tonquelle nicht da, Standard wird benutzt |
| `fx_sens_low` | calm | ruhig |
| `fx_sens_high` | strong | stark |
| `fx_keys` | Effect on the keyboard (Everest Max) | Effekt auf der Tastatur (Everest Max) |
| `fx_keys_help` | Only the Everest Max shows these effects through its live colour stream; the other devices follow the volume. | Nur die Everest Max zeigt diese Effekte über ihren Live-Farbstrom; die anderen Geräte folgen der Lautstärke. |
| `fx_keys_off` | Off (like the other devices) | Aus (wie die anderen Geräte) |
| `fx_keys_spectrum` | Equalizer | Equalizer |
| `fx_keys_spectrum_center` | Equalizer from the middle | Equalizer von der Mitte |
| `fx_keys_bass` | Bass pulse | Bass-Puls |
| `fx_keys_wave` | Wave | Welle |
| `fx_keys_ripple` | Rings | Ringe |
| `fx_keys_sparks` | Sparks | Funken |
| `fx_keys_hue` | Colour wheel | Farbrad |
| `fx_ring_vu` | Ring as a level meter | Ring als Pegelanzeige |
| `fx_ring_vu_hint` | Only with an effect on the keyboard | Nur mit einem Effekt auf der Tastatur |
| `sys_feat_music_lighting` | Lighting follows the music | Licht folgt der Musik |

| `gm_title` | Game mode | Spiele-Modus |
| `gm_enable` | Allow game mode | Spiele-Modus erlauben |
| `gm_hint` | While the program of a profile runs (a game), game mode can lock the Super key's launcher, hold back notifications and apply a scene. What it does is set per profile, on the Profile page. Everything is put back when the game ends. | Solange das Programm eines Profils läuft (ein Spiel), kann der Spiele-Modus das Startmenü der Windows-Taste sperren, Benachrichtigungen zurückhalten und eine Szene anwenden. Was er tut, stellst du pro Profil auf der Profil-Seite ein. Wenn das Spiel endet, wird alles zurückgesetzt. |
| `gm_desktop` | Desktop: {name} | Desktop: {name} |
| `gm_desk_kde` | KDE Plasma | KDE Plasma |
| `gm_desk_gnome` | GNOME | GNOME |
| `gm_desk_other` | other | andere |
| `gm_supported` | supported | unterstützt |
| `gm_unsupported` | not supported here | hier nicht unterstützt |
| `gm_lock` | Lock the Windows key | Windows-Taste sperren |
| `gm_lock_help` | The Super key no longer opens the launcher or the overview. The game still gets the key, and the keyboard itself is not changed. | Die Windows-Taste (Super) öffnet das Startmenü bzw. die Übersicht nicht mehr. Das Spiel bekommt die Taste weiterhin, die Tastatur selbst wird nicht verändert. |
| `gm_dnd` | Do not disturb | Nicht stören |
| `gm_dnd_help` | Desktop notifications stay away while the game runs. | Desktop-Benachrichtigungen bleiben aus, solange das Spiel läuft. |
| `gm_scene` | Apply a scene when the game starts | Szene anwenden, wenn das Spiel startet |
| `gm_scene_none` | No scene | Keine Szene |
| `gm_box_off` | Game mode is switched off. | Der Spiele-Modus ist ausgeschaltet. |
| `gm_open_settings` | Switch it on in Settings | In den Einstellungen einschalten |
| `gm_need_program` | Choose a program above: game mode starts when it runs. | Wähle oben ein Programm: der Spiele-Modus startet, wenn es läuft. |
| `gm_active` | Game mode active: {name} | Spiele-Modus aktiv: {name} |

## Features (features.js, set-features.js, core/features.py)

| key | English | German |
|---|---|---|
| `feat_rail` | Features | Funktionen |
| `feat_intro` | Optional parts of Alpenglow. Off, they do nothing and their pages and key types are hidden; keys you made stay. A switch acts at once. | Optionale Teile von Alpenglow. Aus tun sie nichts, ihre Seiten und Tastentypen sind ausgeblendet; angelegte Tasten bleiben erhalten. Ein Schalter wirkt sofort. |
| `feat_group_integrations` | Integrations | Integrationen |
| `feat_group_light` | Lighting | Licht |
| `feat_group_keys` | Extra keys | Zusatz-Tasten |
| `feat_group_other` | Other | Sonstiges |
| `feat_settings_link` | Settings | Einstellungen |
| `feat_now_on` | Switched on: {name} | Eingeschaltet: {name} |
| `feat_now_off` | Switched off: {name} | Ausgeschaltet: {name} |
| `feat_unavailable` | Not available in this start. | In diesem Start nicht verfügbar. |
| `feat_none` | No optional features are known to this core. | Dieser Kern kennt keine optionalen Funktionen. |
| `feat_type_off` | Switched off: {name}. | Ausgeschaltet: {name}. |
| `feat_type_off_short` | {name} (switched off) | {name} (ausgeschaltet) |
| `feat_open_page` | Settings > Features | Einstellungen > Funktionen |
| `feat_blocked_toast` | Switched off: {name} (Settings > Features) | Ausgeschaltet: {name} (Einstellungen > Funktionen) |
| `feat_page_off` | Switched off: {name} | Ausgeschaltet: {name} |
| `feat_spotify` | Spotify | Spotify |
| `feat_spotify_desc` | Keys and macro steps for the Spotify app: play, skip, volume, playlists. | Tasten und Makro-Schritte für die Spotify-App: abspielen, springen, Lautstärke, Playlists. |
| `feat_openrgb` | OpenRGB | OpenRGB |
| `feat_openrgb_desc` | The PC lighting through OpenRGB: keys, macro steps, scenes and session lighting. | Die PC-Beleuchtung über OpenRGB: Tasten, Makro-Schritte, Szenen und Sitzungsbeleuchtung. |
| `feat_companion` | Companion | Companion |
| `feat_companion_desc` | DisplayPad pages and virtual pads as surfaces in Bitfocus Companion. | DisplayPad-Seiten und virtuelle Pads als Oberflächen in Bitfocus Companion. |
| `feat_homeassistant` | Home Assistant | Home Assistant |
| `feat_homeassistant_desc` | Lighting, profiles and scenes as Home Assistant entities (MQTT). | Beleuchtung, Profile und Szenen als Home-Assistant-Entitäten (MQTT). |
| `feat_session_lighting` | Session lighting | Sitzungsbeleuchtung |
| `feat_session_lighting_desc` | Dims or switches off the lighting while the PC is locked or idle. | Dimmt die Beleuchtung oder schaltet sie aus, wenn der PC gesperrt oder untätig ist. |
| `feat_effects` | Light effects | Licht-Effekte |
| `feat_effects_desc` | Notifications make the lighting blink, the lighting follows the music. | Benachrichtigungen lassen die Beleuchtung blinken, die Beleuchtung folgt der Musik. |
| `feat_scenes` | Scenes | Szenen |
| `feat_scenes_desc` | The lighting of every device at once, on a key, in the tray or on a schedule. | Die Beleuchtung aller Geräte auf einmal, per Taste, im Tray oder nach Zeitplan. |
| `feat_net_keys` | HTTP and MQTT keys | HTTP- und MQTT-Tasten |
| `feat_net_keys_desc` | Keys and macro steps that send an HTTP request or an MQTT message. | Tasten und Makro-Schritte, die eine HTTP-Anfrage oder eine MQTT-Nachricht senden. |
| `feat_timer_keys` | Timer keys | Timer-Tasten |
| `feat_timer_keys_desc` | Timer, stopwatch and counter keys. | Timer-, Stoppuhr- und Zähler-Tasten. |
| `feat_status_keys` | Status keys | Status-Tasten |
| `feat_status_keys_desc` | Keys that show and switch the mic, the speaker, Caps Lock, Num Lock and OBS. | Tasten, die Mikrofon, Lautsprecher, Feststelltaste, Num-Taste und OBS anzeigen und schalten. |
| `feat_profile_keys` | Profile keys | Profil-Tasten |
| `feat_profile_keys_desc` | Keys and macro steps that switch a device profile. | Tasten und Makro-Schritte, die ein Geräteprofil wechseln. |
| `feat_everest_live` | Everest Max live values | Everest-Max-Live-Werte |
| `feat_everest_live_desc` | Own values on the Display Dial in Monitor Mode: a timer, mic mute, Spotify progress. | Eigene Werte auf dem Display Dial im Monitor-Modus: ein Timer, Mikro stumm, Spotify-Fortschritt. |
| `feat_game_mode` | Game mode | Spiele-Modus |
| `feat_game_mode_desc` | Extras while a profile's game runs: Super key lock, do not disturb, a scene. | Extras, während das Spiel eines Profils läuft: Super-Taste sperren, nicht stören, eine Szene. |
| `feat_dashboard` | Dashboard | Dashboard |
| `feat_dashboard_desc` | The tablet dashboard with clock, PC info and Now Playing. | Das Tablet-Dashboard mit Uhr, PC-Werten und Now Playing. |
| `feat_remote` | Remote access | Fernzugriff |
| `feat_remote_desc` | Phones in the same network use the pads and the menu (pairing on its own page). | Handys im selben Netz nutzen die Pads und das Menü (Koppeln auf der eigenen Seite). |
| `feat_system_check` | System check | Systemcheck |
| `feat_system_check_desc` | Says once at start and on a key press when a needed program is missing. | Meldet beim Start und beim Tastendruck einmal, wenn ein nötiges Programm fehlt. |
| `pre_label` | Preset | Vorlage |
| `pre_choose` | Choose a preset | Vorlage wählen |
| `pre_own` | Own presets | Eigene Vorlagen |
| `pre_save` | Save as preset | Als Vorlage speichern |
| `pre_delete` | Delete | Löschen |
| `pre_name` | Name of the preset | Name der Vorlage |
| `pre_overwrite` | Replace the preset “{name}”? | Die Vorlage „{name}“ ersetzen? |
| `pre_delete_ask` | Delete the preset “{name}”? | Die Vorlage „{name}“ löschen? |
| `pre_builtin` | Built-in presets cannot be changed. Choose another name. | Eingebaute Vorlagen lassen sich nicht ändern. Bitte einen anderen Namen wählen. |
| `pre_missing` | This preset no longer exists. | Diese Vorlage gibt es nicht mehr. |
| `sys_win_note_title` | Please note | Bitte beachten |
| `sys_win_mountain` | Mountain Base Camp is running and also drives your devices. Stop it in Settings > System (or close it yourself) so only Alpenglow talks to them. | Mountain Base Camp läuft noch und steuert die Geräte ebenfalls. Beende es unter Einstellungen > System (oder selbst), damit nur Alpenglow mit ihnen spricht. |
| `sys_win_hid` | Device library missing: install the hidapi package | Gerätebibliothek fehlt: Paket hidapi installieren |
| `sys_later` | not available yet on Windows | unter Windows noch nicht verfügbar |
| `sys_toast_later` | {feature}: not available yet on Windows | {feature}: unter Windows noch nicht verfügbar |
| `sys_pc_title` | This PC | Dieser PC |
| `sys_hid_name` | Device library (hidapi) | Gerätebibliothek (hidapi) |
| `sys_hid_help` | Without it no device works. | Ohne sie funktioniert kein Gerät. |
| `sys_webview2_version` | Version {ver} | Version {ver} |
| `sys_winpkgs_audio` | Sound functions (volume, mic, music level) | Klangfunktionen (Lautstärke, Mikrofon, Musikpegel) |
| `sys_winpkgs_media` | Media functions (now playing, Spotify keys) | Medienfunktionen (Wiedergabe, Spotify-Tasten) |
| `sys_winpkgs_help` | Python packages missing, these functions are off: {names}. Install them with pip into the app's Python. | Python-Pakete fehlen, diese Funktionen sind aus: {names}. Mit pip in das Python der App installieren. |
| `sys_mountain_running` | running: {names} | läuft: {names} |
| `sys_mountain_off` | not running | läuft nicht |
| `sys_mountain_stop` | Stop Mountain's Base Camp | Mountain Base Camp beenden |
| `sys_mountain_restore` | Give Mountain's Base Camp back | Mountain Base Camp wieder einschalten |
| `sys_mountain_stop_title` | Stop Mountain's Base Camp? | Mountain Base Camp beenden? |
| `sys_mountain_stop_confirm` | Then only Alpenglow drives your devices. Alpenglow will: | Danach steuert nur noch Alpenglow deine Geräte. Alpenglow wird: |
| `sys_mountain_stop_d_service` | stop Mountain's service and set it to manual start, so it no longer starts with Windows | den Dienst von Mountain anhalten und auf manuellen Start stellen, damit er nicht mehr mit Windows startet |
| `sys_mountain_stop_d_procs` | end its programs: the Base Camp window, its service process and the DisplayPad worker | seine Programme beenden: das Fenster von Base Camp, den Dienstprozess und den DisplayPad-Worker |
| `sys_mountain_d_admin` | Windows will ask for administrator rights for this. | Windows fragt dafür nach Administratorrechten. |
| `sys_mountain_stop_d_undo` | You can undo it here at any time with “Give Mountain's Base Camp back”. Its settings and files stay as they are. | Rückgängig machen geht hier jederzeit mit „Mountain Base Camp wieder einschalten“. Seine Einstellungen und Dateien bleiben, wie sie sind. |
| `sys_mountain_stop_ok` | Stop | Beenden |
| `sys_mountain_restore_title` | Give Mountain's Base Camp back? | Mountain Base Camp wieder einschalten? |
| `sys_mountain_restore_confirm` | Mountain's service will start with Windows again and is started now. Then Mountain's Base Camp drives your devices too: close Alpenglow while you use it. | Der Dienst von Mountain startet wieder mit Windows und wird jetzt gestartet. Dann steuert Mountain Base Camp deine Geräte ebenfalls: Beende Alpenglow, solange du es benutzt. |
| `sys_mountain_restore_ok` | Give back | Wieder einschalten |
| `sys_mountain_start_automatic` | Its service starts with Windows. | Sein Dienst startet mit Windows. |
| `sys_mountain_start_manual` | Its service does not start with Windows (manual start). | Sein Dienst startet nicht mit Windows (manueller Start). |
| `sys_mountain_start_disabled` | Its service is switched off. | Sein Dienst ist deaktiviert. |
| `sys_mountain_job_running` | Waiting for Windows (administrator rights) ... | Warte auf Windows (Administratorrechte) ... |
| `sys_mountain_cancelled` | Cancelled: Windows did not get administrator rights. Nothing was changed. | Abgebrochen: Windows hat keine Administratorrechte bekommen. Nichts wurde geändert. |
| `sys_mountain_stopped` | Mountain's Base Camp is stopped and no longer starts with Windows. | Mountain Base Camp ist beendet und startet nicht mehr mit Windows. |
| `sys_mountain_restored` | Mountain's Base Camp is back: its service runs and starts with Windows again. | Mountain Base Camp ist wieder da: Sein Dienst läuft und startet wieder mit Windows. |
| `sys_mountain_stop_failed` | Mountain's Base Camp could not be stopped completely: {err} | Mountain Base Camp ließ sich nicht vollständig beenden: {err} |
| `sys_mountain_restore_failed` | Mountain's Base Camp could not be switched back on: {err} | Mountain Base Camp ließ sich nicht wieder einschalten: {err} |
| `sys_mountain_err_left` | some of its programs are still running | einige seiner Programme laufen noch |
| `sys_mountain_err_timeout` | Windows did not finish in time | Windows wurde nicht rechtzeitig fertig |
| `sys_mountain_err_no_service` | its service is not installed | sein Dienst ist nicht installiert |
| `sys_mountain_err_demo` | Not in the demo. | Nicht in der Demo. |
| `sys_later_title` | Not available yet on Windows | Unter Windows noch nicht verfügbar |
| `sys_later_help` | These functions need parts of Alpenglow that come with a later version for Windows. Until then they are off. | Diese Funktionen brauchen Teile von Alpenglow, die mit einer späteren Version für Windows kommen. Bis dahin sind sie aus. |
| `feat_later` | Not available yet on Windows. | Unter Windows noch nicht verfügbar. |
| `settings_update_hint_windows_installer` | Download the new setup from the release page and run it. | Lade das neue Setup von der Release-Seite herunter und starte es. |
| `settings_update_hint_windows_portable` | Download the new zip from the release page, close Alpenglow and replace this folder with the one in the zip. | Lade die neue ZIP-Datei von der Release-Seite herunter, beende Alpenglow und ersetze diesen Ordner durch den aus der ZIP-Datei. |
| `settings_update_open_page` | Open release page | Release-Seite öffnen |
| `settings_update_setup_started` | The setup is running: Alpenglow closes and starts again in a moment. | Das Setup läuft: Alpenglow wird beendet und startet gleich wieder. |
| `home_type_vpads` | On the phone or in a window | Auf dem Handy oder im Fenster |
| `vp_home_more` | +{n} more | +{n} weitere |
| `action_type_sound` | Sound | Sound |
| `action_type_sound_hint` | Plays a sound file from your sounds folder when the key is pressed. | Spielt beim Drücken eine Klangdatei aus deinem Sounds-Ordner ab. |
| `action_type_sound_stop` | Stop sounds | Sounds stoppen |
| `macro_step_sound` | Sound | Sound |
| `macro_step_sound_stop` | Stop sounds | Sounds stoppen |
| `feat_soundboard_mic` | Sound keys into the microphone | Sound-Tasten ins Mikrofon |
| `feat_soundboard_mic_desc` | Linux: a microphone "Alpenglow Microphone" carries your microphone and the sounds, for Discord, games or OBS. Pick it there once. | Linux: Ein Mikrofon "Alpenglow Microphone" überträgt dein Mikrofon und die Sounds, für Discord, Spiele oder OBS. Dort einmal auswählen. |
| `snd_pick` | Pick a sound | Sound wählen |
| `snd_none_yet` | No sound yet: add a file | Noch kein Sound: füge eine Datei hinzu |
| `snd_file` | Sound | Sound |
| `snd_add` | Add a sound file... | Sounddatei hinzufügen... |
| `snd_missing` | {name} (missing) | {name} (fehlt) |
| `snd_volume` | Volume | Lautstärke |
| `snd_mode` | On press | Beim Drücken |
| `snd_mode_play` | Play (again on each press) | Abspielen (bei jedem Druck erneut) |
| `snd_mode_toggle` | Play, press again to stop | Abspielen, erneut drücken zum Stoppen |
| `snd_mode_restart` | Start from the beginning | Von vorn beginnen |
| `snd_to_mic` | Also into the microphone | Auch ins Mikrofon |
| `snd_mic_off_hint` | Switch on "Sound keys into the microphone" under Settings > Features. | Schalte "Sound-Tasten ins Mikrofon" unter Einstellungen > Funktionen ein. |
| `snd_mic_windows_hint` | Needs the free VB-Audio Virtual Cable ("CABLE Input", from vb-audio.com/Cable). Alpenglow does not install it. | Braucht das kostenlose VB-Audio Virtual Cable ("CABLE Input", von vb-audio.com/Cable). Alpenglow installiert es nicht. |
| `snd_mic_wav_only` | On Windows only WAV files go into the cable. | Unter Windows gehen nur WAV-Dateien ins Kabel. |
| `snd_mic_windows_use` | In Discord, OBS or the game, pick "CABLE Output" as the microphone. For your own voice too: Control Panel > Sound > Recording, your microphone > Properties > Listen, tick "Listen to this device" and pick "CABLE Input". The key's volume does not apply in the cable. | In Discord, OBS oder im Spiel "CABLE Output" als Mikrofon wählen. Damit auch deine Stimme mitkommt: Systemsteuerung > Sound > Aufnahme, dein Mikrofon > Eigenschaften > Abhören, "Dieses Gerät als Wiedergabequelle verwenden" anhaken und "CABLE Input" wählen. Die Lautstärke der Taste gilt im Kabel nicht. |
| `sk_title` | Sound keys | Sound-Tasten |
| `sk_mic` | Your microphone | Dein Mikrofon |
| `sk_mic_default` | System default | Systemstandard |
| `sk_mic_help` | The microphone that goes into Alpenglow Microphone together with the sounds. | Das Mikrofon, das zusammen mit den Sounds in das Alpenglow Microphone geht. |
| `sk_mic_fallback` | The chosen microphone was not found, the default is used. | Das gewählte Mikrofon wurde nicht gefunden, der Standard wird benutzt. |
| `sk_mic_none` | No microphone found. | Kein Mikrofon gefunden. |
| `sk_mic_missing` | {name} (not connected) | {name} (nicht angeschlossen) |
| `snd_mic_choose_hint` | Choose the microphone under Settings > Sound keys. | Das Mikrofon wählst du unter Einstellungen > Sound-Tasten. |
| `snd_no_player` | Playing needs pw-play (PipeWire) or paplay. | Zum Abspielen wird pw-play (PipeWire) oder paplay gebraucht. |
| `snd_too_large` | The file is bigger than 20 MB. | Die Datei ist größer als 20 MB. |
| `snd_bad_format` | Not a sound file this system can play (WAV, OGG, Opus, FLAC, MP3; Windows: WAV, MP3). | Keine Sounddatei, die dieses System abspielen kann (WAV, OGG, Opus, FLAC, MP3; Windows: WAV, MP3). |
| `snd_preview` | Listen | Anhören |
| `snd_stop_btn` | Stop | Stopp |
| `snd_stop_all` | All sounds | Alle Sounds |
| `snd_phone_hint` | New sound files are added on the PC. | Neue Sounddateien werden am PC hinzugefügt. |
| `dp_steps_title` | Steps | Schritte |
| `dp_steps_help` | The key runs its action, then these steps in order. A pause waits before its step. | Die Taste führt ihre Aktion aus, dann diese Schritte der Reihe nach. Eine Pause wartet vor ihrem Schritt. |
| `dp_step_add` | + Step | + Schritt |
| `dp_step_wait` | Wait before (ms) | Vorher warten (ms) |
| `dp_step_up` | Move up | Nach oben |
| `dp_step_down` | Move down | Nach unten |
| `dp_step_remove` | Remove step | Schritt entfernen |
| `dp_step_limit` | At most {n} steps | Höchstens {n} Schritte |
| `dp_run_restart` | A new press starts the list again | Ein neuer Druck startet die Liste neu |
| `dp_run_stop` | Stop at an error | Bei einem Fehler anhalten |
| `dp_states_key` | Several states | Mehrere Zustände |
| `dp_states_help` | Each press runs the action of the state the key is in and moves on to the next state and its picture. | Jeder Druck führt die Aktion des Zustands aus, in dem die Taste ist, und geht weiter zum nächsten Zustand mit seinem Bild. |
| `dp_state_n` | State {n} | Zustand {n} |
| `dp_state_name_ph` | Name (optional) | Name (optional) |
| `dp_state_name` | Name | Name |
| `dp_state_own` | State 1 is the key itself: its action above and its picture below the states. | Zustand 1 ist die Taste selbst: ihre Aktion oben und ihr Bild unter den Zuständen. |
| `dp_state_add` | + State | + Zustand |
| `dp_state_remove` | Remove state | Zustand entfernen |
| `dp_state_image` | Picture of this state | Bild dieses Zustands |
| `action_type_set_state` | Set a key's state | Zustand einer Taste setzen |
| `dp_set_state_next` | Next state | Nächster Zustand |
| `dp_error_page_not_last` | A page switch can only be the last step. | Ein Seitenwechsel kann nur der letzte Schritt sein. |
| `action_type_popup` | Menu | Menü |
| `dp_menu_items` | Menu items | Menüpunkte |
| `dp_menu_help` | A press opens these items on the keys around this one, on the same page. This key closes the menu again. | Ein Druck öffnet diese Punkte auf den Tasten rundherum, auf derselben Seite. Diese Taste schließt das Menü wieder. |
| `dp_menu_add` | + Item | + Punkt |
| `dp_menu_remove` | Remove item | Punkt entfernen |
| `dp_menu_text` | Text | Text |
| `dp_menu_place` | Where the items go | Wo die Punkte erscheinen |
| `dp_menu_place_nearest` | Nearest first | Nächste zuerst |
| `dp_menu_place_fixed` | On the keys I choose | Auf den Tasten, die ich wähle |
| `dp_menu_slot` | Key | Taste |
| `dp_menu_close_choice` | Close after a choice | Nach einer Wahl schließen |
| `dp_menu_timeout` | Close after (s, 0 = never) | Schließen nach (s, 0 = nie) |
| `dp_menu_template` | Start from | Vorlage |
| `dp_menu_template_none` | None, add the items yourself | Keine, Punkte selbst anlegen |
| `dp_menu_template_replace` | Replace the items with this template? | Die Punkte durch diese Vorlage ersetzen? |
| `dp_menu_tpl_pc_info` | PC info | PC-Info |
| `dp_menu_tpl_media` | Media | Medien |
| `dp_menu_tpl_outputs` | Sound outputs | Tonausgaben |
| `dp_menu_tpl_obs` | OBS scenes | OBS-Szenen |
| `dp_menu_limit` | At most 11 items | Höchstens 11 Punkte |
| `dp_menu_close` | Close menu | Menü schließen |
| `dp_error_nested_menu` | A menu cannot open another menu. | Ein Menü kann kein weiteres Menü öffnen. |
| `dp_error_too_many_steps` | Too many steps (at most 20). | Zu viele Schritte (höchstens 20). |

## Live keys (key-action-form.js, core/livekeys)

| key | English | German |
|---|---|---|
| `action_type_weather` | Weather | Wetter |
| `action_type_weather_hint` | Temperature and sky for a place, from Open-Meteo every 30 minutes. Only the place's coordinates are sent. | Temperatur und Himmel für einen Ort, von Open-Meteo alle 30 Minuten. Nur die Koordinaten des Orts werden gesendet. |
| `action_type_calendar` | Next appointment | Nächster Termin |
| `action_type_calendar_hint` | The next event of a calendar (an ICS address or file), every 10 minutes. | Der nächste Termin eines Kalenders (eine ICS-Adresse oder Datei), alle 10 Minuten. |
| `action_type_countdown` | Countdown | Countdown |
| `action_type_countdown_hint` | Counts down to a date and time and runs its steps at zero. | Zählt bis zu einem Datum und einer Uhrzeit herunter und führt bei null seine Schritte aus. |
| `feat_info_keys` | Weather and calendar keys | Wetter- und Kalendertasten |
| `feat_info_keys_desc` | DisplayPad keys that show the weather (Open-Meteo) or your next appointment. They reach the internet. | DisplayPad-Tasten, die das Wetter (Open-Meteo) oder deinen nächsten Termin zeigen. Sie gehen ins Internet. |
| `lk_place` | Place | Ort |
| `lk_search` | Search | Suchen |
| `lk_no_place` | No place found. | Kein Ort gefunden. |
| `lk_unit` | Unit | Einheit |
| `lk_minmax` | Show lowest and highest | Tiefst- und Höchstwert zeigen |
| `lk_cal_source` | Calendar address or file | Kalenderadresse oder Datei |
| `lk_cal_help` | For Google Calendar: Settings, your calendar, "Secret address in iCal format". The address stays on this PC. | Für Google Kalender: Einstellungen, dein Kalender, "Privatadresse im iCal-Format". Die Adresse bleibt auf diesem PC. |
| `lk_cal_phone` | The calendar address can only be set on the PC. | Die Kalenderadresse kann nur am PC eingestellt werden. |
| `lk_cal_name` | Name on the key | Name auf der Taste |
| `lk_at` | Date and time | Datum und Uhrzeit |
| `lk_label` | Label | Beschriftung |
| `lk_sound` | Sound at zero | Ton bei null |
| `lk_at_zero` | At zero | Bei null |
| `lk_at_zero_help` | Runs once when the countdown reaches zero, whether or not this page is shown. Page, back and key changes are skipped. A press of this key does not run them. | Läuft einmal, wenn der Countdown null erreicht, auch wenn diese Seite nicht gezeigt wird. Seitenwechsel, Zurück und Tastenänderungen werden übersprungen. Ein Druck auf diese Taste führt sie nicht aus. |
| `lk_today` | Today | Heute |
| `lk_tomorrow` | Tomorrow | Morgen |
| `lk_now` | now | jetzt |
| `lk_all_day` | All day | Ganztägig |
| `lk_no_events` | No events | Keine Termine |
| `lk_setup` | Set up on the PC | Am PC einrichten |
| `lk_loading` | ... | ... |
| `lk_unit_days` | days | Tage |
| `lk_unit_hours` | hours | Std. |
| `lk_unit_minutes` | min | Min. |
| `lk_wd_0` | Mon | Mo |
| `lk_wd_1` | Tue | Di |
| `lk_wd_2` | Wed | Mi |
| `lk_wd_3` | Thu | Do |
| `lk_wd_4` | Fri | Fr |
| `lk_wd_5` | Sat | Sa |
| `lk_wd_6` | Sun | So |
| `lk_err_no_answer` | Open-Meteo did not answer. | Open-Meteo hat nicht geantwortet. |
| `lk_err_off` | Switch on "Weather and calendar keys" on the Features page first. | Schalte zuerst "Wetter- und Kalendertasten" auf der Seite Funktionen ein. |
| `lk_err_busy` | One search at a time, please wait a moment. | Immer nur eine Suche, bitte einen Moment warten. |
| `dp_error_menu_countdown` | A countdown cannot be a menu item. | Ein Countdown kann kein Menüpunkt sein. |
| `lk_err_http_429` | Open-Meteo is busy, please try again in a minute. | Open-Meteo ist ausgelastet, bitte in einer Minute noch einmal versuchen. |
| `lk_err_bad_answer` | The answer could not be read. | Die Antwort konnte nicht gelesen werden. |
| `lk_err_too_large` | The answer is too large. | Die Antwort ist zu groß. |
| `lk_past` | This time is in the past: the countdown will not fire. | Diese Zeit liegt in der Vergangenheit: der Countdown löst nicht aus. |
| `feat_notify_keys` | Notification keys | Benachrichtigungstasten |
| `feat_notify_keys_desc` | Desktop notifications flash a key, show the app's icon or open a page. | Desktop-Benachrichtigungen lassen eine Taste blinken, zeigen das Symbol der App oder öffnen eine Seite. |
| `nk_rail` | Notifications | Meldungen |
| `nk_title` | Notification keys | Benachrichtigungstasten |
| `nk_intro` | Rules on the app and the text of a desktop notification make a key flash, show the app's icon or open a page. | Regeln für App und Text einer Desktop-Benachrichtigung lassen eine Taste blinken, zeigen das Symbol der App oder öffnen eine Seite. |
| `nk_add` | Add a rule | Regel hinzufügen |
| `nk_remove` | Remove this rule | Diese Regel entfernen |
| `nk_enabled` | On | An |
| `nk_rule_n` | Rule {n} | Regel {n} |
| `nk_rule_name` | Name | Name |
| `nk_app` | App | App |
| `nk_any_app` | Any app | Jede App |
| `nk_text` | Text contains | Text enthält |
| `nk_text_privacy` | The text is checked on this PC the moment the notification arrives and then forgotten. | Der Text wird auf diesem PC in dem Moment geprüft, in dem die Benachrichtigung eintrifft, und danach vergessen. |
| `nk_effect` | What to show | Was gezeigt wird |
| `nk_effect_flash` | Flash a colour | Farbe blinken |
| `nk_effect_icon` | Show the app's icon or a picture | Symbol der App oder ein Bild zeigen |
| `nk_effect_page` | Open a page | Eine Seite öffnen |
| `nk_color` | Colour | Farbe |
| `nk_picture` | Picture | Bild |
| `nk_picture_app` | The app's own icon | Das eigene Symbol der App |
| `nk_picture_app_use` | Use the app's icon | Symbol der App verwenden |
| `nk_picture_choose` | Choose a picture | Bild wählen |
| `nk_seconds` | Seconds | Sekunden |
| `nk_back` | Go back after (seconds, 0 = stay) | Zurück nach (Sekunden, 0 = bleiben) |
| `nk_target` | Where | Wo |
| `nk_dev_displaypad` | DisplayPad | DisplayPad |
| `nk_page` | Page | Seite |
| `nk_page_current` | The page on the pad | Die Seite auf dem Pad |
| `nk_key` | Key | Taste |
| `nk_dnd` | Stay quiet while Do not disturb is on | Bei "Nicht stören" still bleiben |
| `nk_test` | Test | Testen |
| `nk_page_missing` | The page of this rule is gone. The rule is kept; choose another page. | Die Seite dieser Regel gibt es nicht mehr. Die Regel bleibt erhalten; wähle eine andere Seite. |
| `nk_pad_missing` | The pad of this rule is gone. The rule is kept; choose another pad. | Das Pad dieser Regel gibt es nicht mehr. Die Regel bleibt erhalten; wähle ein anderes Pad. |
| `nk_watcher_off` | Not listening | Hört nicht zu |
| `nk_watcher_no_rules` | Listens as soon as a rule is on | Hört zu, sobald eine Regel an ist |
| `nk_watcher_connecting` | Connecting to the notification bus ... | Verbindet sich mit dem Benachrichtigungsbus ... |
| `nk_watcher_watching` | Listening for notifications | Hört auf Benachrichtigungen |
| `nk_watcher_refused` | The desktop refused to share notifications | Der Desktop gibt Benachrichtigungen nicht frei |
| `nk_watcher_unavailable` | No notification bus found, trying again | Kein Benachrichtigungsbus gefunden, versucht es erneut |
| `nk_watcher_unsupported` | Not available on this system | Auf diesem System nicht verfügbar |
| `nk_err_bad_rule` | A rule has a value that is not allowed. | Eine Regel hat einen nicht erlaubten Wert. |
| `nk_err_bad_target` | The target of a rule is not valid. | Das Ziel einer Regel ist ungültig. |
| `nk_err_bad_color` | A colour must look like #ff8800. | Eine Farbe muss so aussehen: #ff8800. |
| `nk_err_bad_effect` | Unknown effect. | Unbekannter Effekt. |
| `nk_err_too_many` | At most 20 rules. | Höchstens 20 Regeln. |
| `feat_downloads` | Downloads | Downloads |
| `feat_downloads_desc` | Icon packs and ready pads from the basecamp-plugins repository. | Symbolpakete und fertige Pads aus dem Repository basecamp-plugins. |
| `dl_rail` | Downloads | Downloads |
| `dl_title` | Downloads | Downloads |
| `dl_icons` | Icon packs | Symbolpakete |
| `dl_pads` | Ready pads | Fertige Pads |
| `dl_install` | Install | Installieren |
| `dl_installed` | Installed | Installiert |
| `dl_update` | Update | Aktualisieren |
| `dl_add_pad` | Add as a new pad | Als neues Pad hinzufügen |
| `dl_with_commands` | with its commands | mit seinen Befehlen |
| `dl_commands_warn` | {n} keys of this pad run commands on this PC. Leave this off unless you trust the pack. | {n} Tasten dieses Pads führen Befehle auf diesem PC aus. Lass das aus, wenn du dem Paket nicht vertraust. |
| `dl_remove` | Remove | Entfernen |
| `dl_reload` | Reload | Neu laden |
| `dl_reload_list` | Reload the list | Liste neu laden |
| `dl_source` | Everything here comes from the basecamp-plugins repository and is checked against its checksum before it is used. | Alles hier stammt aus dem Repository basecamp-plugins und wird vor der Verwendung gegen seine Prüfsumme geprüft. |
| `dl_empty` | Nothing to download yet. | Noch nichts zum Herunterladen. |
| `dl_size_kb` | {n} kB | {n} kB |
| `dl_size_mb` | {n} MB | {n} MB |
| `dl_by` | by {name} | von {name} |
| `dl_count_icons` | {n} pictures | {n} Bilder |
| `dl_grid` | {rows} x {cols} keys | {rows} x {cols} Tasten |
| `dl_too_new` | This pack needs version {ver} or newer. | Dieses Paket braucht Version {ver} oder neuer. |
| `dl_added_pad` | Pad "{name}" added. | Pad "{name}" hinzugefügt. |
| `dl_added_icons` | Icon pack "{name}" installed ({n} pictures). | Symbolpaket "{name}" installiert ({n} Bilder). |
| `dl_open_pad` | Open the pad | Pad öffnen |
| `dl_open_library` | Pick a picture | Bild wählen |
| `dl_err_network` | The repository cannot be reached. Check your connection. | Das Repository ist nicht erreichbar. Prüfe deine Verbindung. |
| `dl_err_not_found` | The file is not on the server any more. Reload the list. | Die Datei liegt nicht mehr auf dem Server. Lade die Liste neu. |
| `dl_err_changed` | The pack changed on the server, reload the list. | Das Paket hat sich auf dem Server geändert, lade die Liste neu. |
| `dl_err_too_large` | The pack is too large. | Das Paket ist zu groß. |
| `dl_err_bad_package` | The pack cannot be read. | Das Paket kann nicht gelesen werden. |
| `dl_err_no_images` | The pack holds no usable pictures. | Das Paket enthält keine brauchbaren Bilder. |
| `dl_err_no_space` | There is not enough free space. | Es ist nicht genug Platz frei. |
| `dl_err_busy` | Another download is running. | Es läuft schon ein anderer Download. |
| `dl_err_cancelled` | Cancelled. | Abgebrochen. |
| `dl_err_unknown_pack` | This pack is not in the list any more. Reload the list. | Dieses Paket steht nicht mehr in der Liste. Lade die Liste neu. |
| `dl_err_too_new` | This pack needs a newer version of the application. | Dieses Paket braucht eine neuere Version der Anwendung. |
| `dl_err_failed` | The download failed. | Der Download ist fehlgeschlagen. |
| `dl_err_bad_index` | The list of packs cannot be read. | Die Paketliste kann nicht gelesen werden. |
| `dl_err_off` | Switch on Downloads under Features first. | Schalte zuerst Downloads unter Funktionen ein. |
| `feat_discord` | Discord | Discord |
| `feat_discord_desc` | Keys that mute, deafen, push to talk and join voice channels in the Discord app on this PC. | Tasten, die im Discord-Programm auf diesem PC stummschalten, den Ton abschalten, Push-to-Talk bieten und Sprachkanälen beitreten. |
| `action_type_discord` | Discord | Discord |
| `action_type_discord_hint` | Mutes, deafens, talks while the key is held, or joins and leaves a voice channel in the Discord app on this PC. Set it up once under Settings, Discord. | Schaltet in der Discord-App auf diesem PC das Mikrofon oder den Ton ab, spricht solange die Taste gehalten wird oder tritt einem Sprachkanal bei und verlässt ihn. Einmal einrichten unter Einstellungen, Discord. |
| `dc_title` | Discord | Discord |
| `dc_help` | Alpenglow controls the Discord app on this PC through its local interface. Discord only allows this for an application you registered yourself; the steps are above. | Alpenglow steuert die Discord-App auf diesem PC über deren lokale Schnittstelle. Discord erlaubt das nur für eine Anwendung, die du selbst registriert hast; die Schritte stehen oben. |
| `dc_guide_title` | Set up Discord | Discord einrichten |
| `dc_copied` | Copied | Kopiert |
| `dc_guide_1` | Open {url}, sign in with your Discord account and choose New Application. Any name will do, and the app does not need verifying. | Öffne {url}, melde dich mit deinem Discord-Konto an und wähle oben rechts Erstellen (New Application). Der Name ist beliebig, die App-Verifizierung brauchst du nicht. |
| `dc_guide_2` | Under OAuth2, copy the Client ID, press Reset Secret and copy the Client Secret. Under Redirects add {redirect} and save the changes. | Kopiere unter OAuth2 die Client-ID, wähle Geheimen Schlüssel zurücksetzen (Reset Secret) und kopiere den Schlüssel. Füge unter Weiterleitungen {redirect} hinzu und klicke unten auf Änderungen speichern. |
| `dc_guide_3` | Paste both here and press Authorise. Discord asks once whether Alpenglow may control your voice settings; allow it. | Füge beide hier ein und wähle Autorisieren. Discord fragt einmal, ob Alpenglow deine Spracheinstellungen steuern darf; erlaube es. |
| `dc_guide_4` | Discord lets only the owner of an application (and its testers) use these controls, which is why each person registers their own. The secret and the authorisation stay on this PC. | Discord erlaubt diese Steuerung nur dem Besitzer einer Anwendung (und ihren Testern); deshalb registriert jeder seine eigene. Das Secret und die Autorisierung bleiben auf diesem PC. |
| `dc_client_id` | Client ID | Client ID |
| `dc_secret` | Client secret | Client Secret |
| `dc_secret_help` | Only kept on this PC and never shown again. | Bleibt nur auf diesem PC und wird nie wieder angezeigt. |
| `dc_save` | Save | Speichern |
| `dc_authorize` | Authorise | Autorisieren |
| `dc_authorize_again` | Authorise again | Erneut autorisieren |
| `dc_logout` | Forget the authorisation | Autorisierung vergessen |
| `dc_user` | Authorised as {user} | Autorisiert als {user} |
| `dc_state_off` | Discord is switched off (Settings, Features). | Discord ist ausgeschaltet (Einstellungen, Funktionen). |
| `dc_state_no_app` | Enter the Client ID and the Client Secret of your application. | Trage die Client ID und das Client Secret deiner Anwendung ein. |
| `dc_state_searching` | Waiting for the Discord app on this PC. | Warte auf die Discord-App auf diesem PC. |
| `dc_state_needs_auth` | Discord has not been authorised yet. Press Authorise. | Discord ist noch nicht autorisiert. Wähle Autorisieren. |
| `dc_state_authorizing` | Waiting for your permission in Discord. | Warte auf deine Erlaubnis in Discord. |
| `dc_state_ready` | Connected to Discord. | Mit Discord verbunden. |
| `dc_state_error` | Discord does not know this Client ID. | Discord kennt diese Client ID nicht. |
| `dc_op_mute` | Mute the microphone | Mikrofon stummschalten |
| `dc_op_deafen` | Deafen | Ton abschalten |
| `dc_op_ptt` | Push to talk | Push to Talk |
| `dc_op_ptt_end` | End of push to talk | Ende von Push to Talk |
| `dc_op_join` | Join a voice channel | Sprachkanal beitreten |
| `dc_op_leave` | Leave the voice channel | Sprachkanal verlassen |
| `dc_channel` | Voice channel | Sprachkanal |
| `dc_not_connected` | Discord is not connected: the channels cannot be listed. | Discord ist nicht verbunden: die Kanäle können nicht aufgelistet werden. |
| `dc_bad_client_id` | That is not an application ID: it is a number of 17 to 20 digits. | Das ist keine Anwendungs-ID: sie besteht aus 17 bis 20 Ziffern. |
| `dc_bad_secret` | That does not look like a client secret. | Das sieht nicht nach einem Client Secret aus. |
| `dc_auth_no_redirect` | Your Discord application has no redirect yet: add http://localhost under OAuth2 > Redirects, save, then press Authorise. | In deiner Discord-Anwendung fehlt noch der Redirect: trage unter OAuth2 > Weiterleitungen http://localhost ein, speichere und wähle dann Autorisieren. |
| `dc_auth_oauth` | Discord refused the authorisation (OAuth2 error). Check the application's OAuth2 settings, then press Authorise. | Discord hat die Autorisierung abgelehnt (OAuth2-Fehler). Prüfe die OAuth2-Einstellungen der Anwendung und wähle dann Autorisieren. |
| `dc_auth_needs_auth` | Discord did not accept the Client Secret. Copy it again (Reset Secret), save, then press Authorise. | Discord hat das Client Secret nicht angenommen. Kopiere es neu (Reset Secret), speichere und wähle dann Autorisieren. |
| `dc_auth_network` | discord.com could not be reached. Check the connection, then press Authorise. | discord.com war nicht erreichbar. Prüfe die Verbindung und wähle dann Autorisieren. |
| `dc_auth_timeout` | There was no answer in Discord in time. Press Authorise to ask again. | In Discord kam nicht rechtzeitig eine Antwort. Wähle Autorisieren, um erneut zu fragen. |
| `dc_denied` | You did not allow it in Discord. Press Authorise to ask again. | Du hast es in Discord nicht erlaubt. Wähle Autorisieren, um erneut zu fragen. |
| `dc_ptt_hint` | Hold the key on the pad to talk. On a phone it does nothing. | Halte die Taste am Pad gedrückt, um zu sprechen. Am Handy tut sie nichts. |
| `status_kind_discord_mute` | Discord microphone | Discord-Mikrofon |
| `status_kind_discord_deaf` | Discord sound | Discord-Ton |
| `pin_title` | Pinned | Angeheftet |
| `pin_show_on_home` | Show on the home page | Auf der Startseite zeigen |
| `pin_unpin` | Remove from the home page | Von der Startseite entfernen |
| `pin_show_on_pad` | Show on the pad | Auf dem Pad zeigen |
| `pin_dp_absent` | The DisplayPad is not connected. | Das DisplayPad ist nicht verbunden. |
| `pin_move_up` | Move up | Nach oben |
| `pin_move_down` | Move down | Nach unten |
| `pin_drag` | Drag to change the order (or Alt and the arrow keys) | Ziehen, um die Reihenfolge zu ändern (oder Alt und die Pfeiltasten) |
| `pin_too_many` | At most 12 cards fit on the home page. | Auf die Startseite passen höchstens 12 Karten. |
| `pin_empty_hint` | Pin a DisplayPad page or a virtual pad to show it here. | Hefte eine DisplayPad-Seite oder ein virtuelles Pad an, um sie hier zu zeigen. |
| `home_type_vpads_short` | Virtual pad | Virtuelles Pad |
| `action_type_window` | Window | Fenster |
| `action_type_window_hint` | Acts on the window that is in front. | Wirkt auf das Fenster im Vordergrund. |
| `feat_window_keys` | Window keys | Fenstertasten |
| `feat_window_keys_desc` | Keys that move, maximise, snap, minimise or close the window in front, and take a screenshot of a region. They use KWin, GNOME's shortcuts or Windows. | Tasten, die das Fenster im Vordergrund verschieben, maximieren, andocken, minimieren oder schließen, und ein Bildschirmfoto eines Bereichs machen. Sie nutzen KWin, die Tastenkürzel von GNOME oder Windows. |
| `macro_step_window` | Window | Fenster |
| `wk_op_next_monitor` | To the next monitor | Auf den nächsten Bildschirm |
| `wk_op_maximize` | Maximise / restore | Maximieren / wiederherstellen |
| `wk_op_minimize` | Minimise | Minimieren |
| `wk_op_close` | Close | Schließen |
| `wk_op_snap_left` | Snap left | Links andocken |
| `wk_op_snap_right` | Snap right | Rechts andocken |
| `wk_op_screenshot` | Screenshot of a region | Bildschirmfoto eines Bereichs |
| `wk_why_no_dbus` | No session bus. | Kein Sitzungsbus. |
| `wk_why_kwin_failed` | KWin did not run the script. | KWin hat das Skript nicht ausgeführt. |
| `wk_why_no_shortcut` | GNOME has no shortcut for this. Set one in GNOME's keyboard settings. | GNOME hat dafür kein Tastenkürzel. Lege eins in den Tastatureinstellungen von GNOME fest. |
| `wk_why_no_input_tool` | Needs ydotool on Wayland. | Braucht ydotool unter Wayland. |
| `wk_why_desktop_unsupported` | Not possible on this desktop. | Auf diesem Desktop nicht möglich. |
| `wk_why_no_portal` | Needs the desktop portal (xdg-desktop-portal). | Braucht das Desktop-Portal (xdg-desktop-portal). |
| `wk_why_portal_failed` | The desktop portal refused. | Das Desktop-Portal hat abgelehnt. |
| `wk_why_no_window` | No window in front. | Kein Fenster im Vordergrund. |
| `wk_why_win32_failed` | Windows refused. | Windows hat abgelehnt. |
| `feat_pad_mirror` | Window on the DisplayPad | Fenster auf dem DisplayPad |
| `feat_pad_mirror_desc` | Shows one window or a screen region across the DisplayPad's keys, up to 10 times a second. Uses the desktop portal and GStreamer (Windows: GDI). | Zeigt ein Fenster oder einen Bildschirmbereich über die Tasten des DisplayPad, bis zu 10-mal pro Sekunde. Nutzt das Desktop-Portal und GStreamer (Windows: GDI). |
| `mir_title` | Window on the pad | Fenster auf dem Pad |
| `mir_help` | Only the 12 key windows are visible; what lies between them is hidden by the frame. The keys keep their actions. | Nur die 12 Tastenfenster sind sichtbar; was dazwischen liegt, verdeckt der Rahmen. Die Tasten behalten ihre Aktionen. |
| `mir_window` | Show a window | Ein Fenster zeigen |
| `mir_region` | Show a screen region | Einen Bildschirmbereich zeigen |
| `mir_restart` | Start again | Wieder starten |
| `mir_stop` | Stop | Beenden |
| `mir_use_region` | Use this region | Diesen Bereich nehmen |
| `mir_keep_aspect` | Keep the pad's shape (10:3) | Form des Pads behalten (10:3) |
| `mir_fps` | Frames per second | Bilder pro Sekunde |
| `mir_monitor` | Monitor | Bildschirm |
| `mir_pick_window` | Window | Fenster |
| `mir_running` | Showing on the pad | Wird auf dem Pad gezeigt |
| `mir_stopped` | Not running | Läuft nicht |
| `mir_reason_source_gone` | The window was closed. | Das Fenster wurde geschlossen. |
| `mir_reason_closed` | The desktop ended the screen sharing. | Der Desktop hat die Bildschirmfreigabe beendet. |
| `mir_reason_pad_gone` | The DisplayPad was unplugged. | Das DisplayPad wurde abgesteckt. |
| `mir_reason_cancelled` | Cancelled. | Abgebrochen. |
| `mir_reason_off` | Switched off in the features. | In den Funktionen ausgeschaltet. |
| `mir_reason_quit` | The application was closed. | Die Anwendung wurde beendet. |
| `mir_why_no_portal` | The desktop portal is missing. Install xdg-desktop-portal and the one of your desktop (for KDE xdg-desktop-portal-kde, for GNOME xdg-desktop-portal-gnome). | Das Desktop-Portal fehlt. Installiere xdg-desktop-portal und das deines Desktops (für KDE xdg-desktop-portal-kde, für GNOME xdg-desktop-portal-gnome). |
| `mir_why_no_gstreamer` | GStreamer parts are missing: | Es fehlen Teile von GStreamer: |
| `mir_why_no_pad` | No DisplayPad connected. | Kein DisplayPad angeschlossen. |
| `mir_install_fedora` | Fedora / Nobara | Fedora / Nobara |
| `mir_install_debian` | Debian / Ubuntu / Mint | Debian / Ubuntu / Mint |
| `mir_install_arch` | Arch / CachyOS | Arch / CachyOS |
| `mir_install_opensuse` | openSUSE | openSUSE |
| `dl_again_title` | Add this pad again? | Dieses Pad noch einmal hinzufügen? |
| `dl_again` | "{name}" was added before. Adding it again makes one more pad. | "{name}" wurde schon hinzugefügt. Noch einmal hinzufügen ergibt ein weiteres Pad. |
| `kd_open` | Design a picture | Bild gestalten |
| `kd_edit` | Edit design | Gestaltung bearbeiten |
| `kd_title` | Key designer | Tasten-Designer |
| `kd_tab_symbol` | Symbol | Symbol |
| `kd_tab_emoji` | Emoji | Emoji |
| `kd_tab_ideas` | Ideas | Ideen |
| `kd_search` | Search symbols | Symbole suchen |
| `kd_more` | More | Mehr |
| `kd_none_found` | No symbol found. | Kein Symbol gefunden. |
| `kd_no_icons` | The symbols are missing in this installation. Update Alpenglow to get them. | Die Symbole fehlen in dieser Installation. Aktualisiere Alpenglow, um sie zu bekommen. |
| `kd_emoji_hint` | Type or paste one emoji | Ein Emoji eingeben oder einfügen |
| `kd_bg` | Background | Hintergrund |
| `kd_bg_plain` | One colour | Eine Farbe |
| `kd_bg_gradient` | Gradient | Verlauf |
| `kd_angle` | Angle | Winkel |
| `kd_symbol_colour` | Symbol colour | Symbolfarbe |
| `kd_symbol_size` | Symbol size | Symbolgröße |
| `kd_text` | Text | Text |
| `kd_text_colour` | Text colour | Textfarbe |
| `kd_text_size` | Text size | Textgröße |
| `kd_pos_top` | Top | Oben |
| `kd_pos_bottom` | Bottom | Unten |
| `kd_pos_none` | No text | Kein Text |
| `kd_shape` | Shape | Form |
| `kd_shape_square` | Square | Eckig |
| `kd_shape_rounded` | Rounded | Abgerundet |
| `kd_save` | Save picture | Bild speichern |
| `kd_saved` | Saved in Your pictures. | In "Eigene Bilder" gespeichert. |
| `kd_idea_mute` | Mute | Stumm |
| `kd_idea_mic` | Microphone | Mikrofon |
| `kd_idea_obs_scene` | OBS scene | OBS-Szene |
| `kd_idea_play` | Play | Abspielen |
| `kd_idea_next` | Next | Weiter |
| `kd_idea_volume` | Volume | Lautstärke |
| `kd_err_bad_colour` | Not a colour. | Keine Farbe. |
| `kd_err_bad_icon` | That symbol does not exist. | Dieses Symbol gibt es nicht. |
| `kd_err_no_emoji` | This system has no colour emoji font Pillow can draw. | Dieses System hat keine Farb-Emoji-Schrift, die Pillow zeichnen kann. |
| `kd_err_bad_text` | The text cannot be used. Check its length (24 characters at most), size and position. | Der Text kann nicht verwendet werden. Prüfe Länge (höchstens 24 Zeichen), Größe und Position. |
| `kd_err_bad_scale` | The symbol size must be between 30 and 100. | Die Symbolgröße muss zwischen 30 und 100 liegen. |
| `kd_err_bad_shape` | That shape does not exist. | Diese Form gibt es nicht. |
| `kd_err_bad_spec` | This design cannot be read. | Diese Gestaltung kann nicht gelesen werden. |
| `kd_err_no_icons` | The symbols are missing in this installation. | Die Symbole fehlen in dieser Installation. |
| `kd_err_not_found` | The picture was not found. | Das Bild wurde nicht gefunden. |
| `kd_err_not_allowed` | Only pictures of your library have a design. | Nur Bilder deiner Bibliothek haben eine Gestaltung. |
| `dp_tg_basic` | Basics | Grundlagen |
| `dp_tg_media` | Media and sound | Medien und Ton |
| `dp_tg_display` | Display | Anzeige |
| `dp_tg_control` | Control | Steuerung |
| `dp_tg_services` | Services | Dienste |
| `dp_tg_other` | More | Weitere |
| `ui_name_missing` | Please enter a name. | Bitte gib einen Namen ein. |
| `vp_pad_default` | Pad {n} | Pad {n} |
| `pf_reload` | Reload list | Liste neu laden |
| `pf_missing` | {name} (not found) | {name} (nicht gefunden) |
| `pf_loading` | Asking the plugin... | Frage das Plugin ... |
| `pf_none` | Nothing to pick yet | Noch nichts zur Auswahl |
| `feat_profile_focus` | Profiles follow the focused window | Profile folgen dem Fenster mit Fokus |
| `feat_profile_focus_desc` | A profile can switch while its program's window has the focus, not only while the program runs. Needs KDE Plasma, an X11 desktop or Windows. | Ein Profil kann wechseln, solange das Fenster seines Programms den Fokus hat, nicht nur solange das Programm läuft. Braucht KDE Plasma, einen X11-Desktop oder Windows. |
| `feat_unavailable_why` | Not available on this desktop: {why} | Auf diesem Desktop nicht verfügbar: {why} |
| `focus_why_gnome_wayland` | GNOME on Wayland gives programs no way to see the focused window. | GNOME unter Wayland lässt Programme das Fenster mit Fokus nicht sehen. |
| `focus_why_wayland_other` | This Wayland desktop gives programs no way to see the focused window. | Dieser Wayland-Desktop lässt Programme das Fenster mit Fokus nicht sehen. |
| `focus_why_no_dbus` | The session bus cannot be reached. | Der Sitzungsbus ist nicht erreichbar. |
| `focus_why_no_display` | No local X11 display was found. | Keine lokale X11-Anzeige gefunden. |
| `focus_why_no_session` | No desktop session was found. | Keine Desktop-Sitzung gefunden. |
| `prof_mode_label` | Switch to this profile | Zu diesem Profil wechseln |
| `prof_mode_run` | while the program runs | solange das Programm läuft |
| `prof_mode_focus` | while its window has the focus | solange sein Fenster den Fokus hat |
| `prof_mode_off` | Following the focused window is switched off. | Dem Fenster mit Fokus zu folgen ist ausgeschaltet. |
| `prof_err_bad_mode` | This is not a mode of a program rule | Das ist kein Modus einer Programmregel |
| `focus_why_failed` | The focused window could not be followed just now. The app tries again. | Dem Fenster mit Fokus konnte eben nicht gefolgt werden. Die App versucht es erneut. |
| `feat_steam` | Steam | Steam |
| `feat_steam_desc` | Launch keys with game covers, a key that shows the game you play, and a profile for each game. It reads Steam's files on this PC; nothing goes online. | Starttasten mit Spiele-Covern, eine Taste, die das gerade gespielte Spiel zeigt, und ein Profil für jedes Spiel. Gelesen werden nur die Steam-Dateien auf diesem PC, es geht nichts ins Internet. |
| `action_type_steam` | Steam | Steam |
| `action_type_steam_hint` | Starts an installed Steam game, or shows the game that is running now with its cover and play time. | Startet ein installiertes Steam-Spiel oder zeigt das gerade laufende Spiel mit Cover und Spielzeit. |
| `steam_none` | No game | Kein Spiel |
| `steam_op` | What the key does | Was die Taste tut |
| `steam_op_launch` | Start a game | Ein Spiel starten |
| `steam_op_now` | Now playing | Läuft gerade |
| `steam_game` | Game | Spiel |
| `steam_game_pick` | Choose a game | Spiel wählen |
| `steam_use_cover` | Use the cover | Cover verwenden |
| `steam_cover_failed` | Steam has no cover for this game. | Steam hat kein Cover für dieses Spiel. |
| `steam_none_found` | No Steam games found: no game is installed yet. | Keine Steam-Spiele gefunden: Es ist noch kein Spiel installiert. |
| `steam_not_installed` | Steam was not found on this PC. | Steam wurde auf diesem PC nicht gefunden. |
| `steam_game_missing` | Not installed any more: {name} | Nicht mehr installiert: {name} |
| `steam_help_launch` | Pressing the key starts the game in Steam. A key without a picture gets the cover when you apply it. | Ein Tastendruck startet das Spiel in Steam. Eine Taste ohne Bild bekommt beim Übernehmen das Cover. |
| `steam_help_now` | The key shows the game that is running with its cover and how long it has been running. Pressing it does nothing. | Die Taste zeigt das laufende Spiel mit Cover und Spielzeit. Ein Druck darauf tut nichts. |
| `prof_steam_game` | Steam game... | Steam-Spiel... |
| `prof_steam_title` | Choose a Steam game | Steam-Spiel wählen |
| `prof_steam_help` | The profile switches while this game runs. | Das Profil wechselt, solange dieses Spiel läuft. |
| `prof_steam_filter` | Search games | Spiele suchen |
| `prof_steam_game_n` | Steam game {id} | Steam-Spiel {id} |
| `prof_steam_rule` | Steam game: {name} | Steam-Spiel: {name} |
| `em_set_replay` | Lighting at start | Beleuchtung beim Start |
| `em_set_replay_help` | The keyboard keeps Custom in its own memory, but it forgets an effect when it loses power. With this on, the last effect is sent again when the app starts and when the keyboard is plugged in. | Die Tastatur behält Custom in ihrem eigenen Speicher, vergisst aber einen Effekt, wenn sie keinen Strom hat. Ist dies an, wird der letzte Effekt beim Start der App und beim Einstecken der Tastatur erneut gesendet. |
| `em_replay_on` | Send the last effect again at start | Letzten Effekt beim Start erneut senden |
| `em_rgb_flash_note` | Saved in device memory | Im Gerätespeicher gespeichert |
