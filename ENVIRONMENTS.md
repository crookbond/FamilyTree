# Prod vs test

| | Production (your real family tree) | Test (seed data, test scripts) |
|---|---|---|
| Neo4j database | `familytree` | `familytree-test` |
| Backend | `python app.py` → port 5000 | `python app.py --test` → port 5001 |
| Web app | `npm run dev` → http://localhost:3000 | `npm run dev:test` → http://localhost:3001 (orange TEST banner) |
| Emails | sent if SMTP is configured | never sent (printed to the console) |

Both can run at the same time. Logins are kept separately per port in the browser.

## Rules
- Everything in `backend/tests/` (tests, seed scripts, clear scripts) imports `testenv` first,
  which switches to the test database and **exits if it would touch production**. New scripts
  there must start with `import testenv`.
- Scripts in `backend/tools/` work on **production by default**; add `--test` to run them on test.
  `reset_database.py` asks you to type the database name before wiping production.
- `python init_db.py --test` sets up the test schema; sample data is only offered in test.
- Database names can be changed in `backend/.env`: `NEO4J_DATABASE` (prod) and
  `NEO4J_TEST_DATABASE` (test). Neo4j names allow letters, digits, dots and dashes only.

## Common commands (from `backend/`)
```
python app.py --test                      # test backend
python tests/fast_seed_1000.py            # ~1,000 people in realistic families (6 generations) + answer key
python tests/test_kinship_engine.py        # relations vs the answer key (no backend needed)
python tests/test_assistant_sentences.py  # sentences through the API (needs: python app.py --test)
python tests/run_all_tests.py             # whole test suite (needs the test backend running)
python tools/check_database.py --test     # look at the test database
```

## Pictures and AI pictures

- Uploaded pictures are saved in `backend/uploads/<database>/` (kept out of git) and served at
  `/api/photos/<random-name>.jpg`. The random name is the key: there is no sign-in on picture
  files, because an `<img>` tag can't send one. Back this folder up with the database.
- Uploads are re-encoded as JPEG, which drops EXIF data such as GPS location.
- AI pictures use the model named by `IMAGE_PROVIDER` in `backend/.env`. The default, `stub`,
  makes an offline preview that blends the chosen photos. To use a real image model, add a
  provider class in `backend/services/image_gen.py` (it receives the relatives' photos, their
  relation and a ready-made prompt from `build_prompt`), put its API key in `.env`, and set
  `IMAGE_PROVIDER` to its name.
