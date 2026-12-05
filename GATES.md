# Gates: Support Knowledge Assistant (Simulated)

OWNS: GATES.md, intent-matrix.csv, synthetic-test-cases.csv, assistant.py, verify.py, working-output.csv, validation-results.csv, validation-evidence.txt, README.md

Scope: Build and validate a simulated support knowledge assistant with intent matrix, working output, validation evidence, and user manual using only supplied and clearly labeled synthetic inputs.

- [x] G1: Supplied original files remain unmodified and match expected schema
  CHECK: python verify.py --check-originals
  EXPECT: ORIGINALS_INTACT_OK
  EVIDENCE: automatic-evidence=v1; definition-sha256=202b65d1b6de51e4c37d3767a5d6e5fc9106fc45dd0fee25c1e194f96dec4a99; exit=0; EXPECT=matched; output-sha256=e61bf34a4abacf7355e0cf18fdbdbcd5f28735691aec663b5673d024b44ffc36; output-bytes=186; shell=C:\WINDOWS\system32\cmd.exe; cwd=C:\Users\Sunay Hegde\Desktop\Internship\Task1; path=4ee3eeb7a46c/45 entries

- [x] G2: Intent matrix groups all supplied intents with expected answers and abstentions
  CHECK: python verify.py --check-matrix
  EXPECT: INTENT_MATRIX_OK
  EVIDENCE: automatic-evidence=v1; definition-sha256=65e0e269b9f38cda60141624c934beea16795b8bffe6382ffefe88134b9173d0; exit=0; EXPECT=matched; output-sha256=65bbc9c14feb9697eca006374f9b2c6cc5d1900e15f0f76737a75102bc1244e2; output-bytes=89; shell=C:\WINDOWS\system32\cmd.exe; cwd=C:\Users\Sunay Hegde\Desktop\Internship\Task1; path=4ee3eeb7a46c/45 entries

- [x] G3: Assistant produces working output from original and synthetic inputs
  CHECK: python assistant.py --verify-run
  EXPECT: ASSISTANT_RUN_OK
  EVIDENCE: automatic-evidence=v1; definition-sha256=063f967fb5f968a20f92f1607d25a1f11c5609101af00c75661b53f5b924478a; exit=0; EXPECT=matched; output-sha256=568870472b695eefe9a805607c434147319099d690a0a9eb56c8662cf040c3f9; output-bytes=121; shell=C:\WINDOWS\system32\cmd.exe; cwd=C:\Users\Sunay Hegde\Desktop\Internship\Task1; path=4ee3eeb7a46c/45 entries

- [x] G4: Validation suite passes normal, missing-input, and constraint-violation cases
  CHECK: python verify.py --run-all
  EXPECT: VALIDATION_SUITE_OK
  EVIDENCE: automatic-evidence=v1; definition-sha256=e97960152ac15796c720b752c0f2d89243fc02767bdb01100e30329f974e5a8d; exit=0; EXPECT=matched; output-sha256=78b2f975336f5121b8d61e539d230797daa731856b8c9a6c6adbc312ec88c013; output-bytes=2340; shell=C:\WINDOWS\system32\cmd.exe; cwd=C:\Users\Sunay Hegde\Desktop\Internship\Task1; path=4ee3eeb7a46c/45 entries

- [x] G5: User manual and documentation cover navigation, assumptions, decisions, and limitations
  CHECK: python verify.py --check-docs
  EXPECT: DOCS_CHECK_OK
  EVIDENCE: automatic-evidence=v1; definition-sha256=e497285da858351cb100c015ef1eb8db4232900f90a74c7276727da2564596d3; exit=0; EXPECT=matched; output-sha256=3e19b34c65f5909cbf1b90cdcf897bdbb1875da0f88658943ae63dc753a4887f; output-bytes=91; shell=C:\WINDOWS\system32\cmd.exe; cwd=C:\Users\Sunay Hegde\Desktop\Internship\Task1; path=4ee3eeb7a46c/45 entries

- [x] G6: Gate ledger passes strict lint rules
  CHECK: node "C:\Users\Sunay Hegde\.gemini\config\skills\unlazy\scripts\gate-lint.mjs" --strict GATES.md
  EXPECT: LINT OK
  EVIDENCE: automatic-evidence=v1; definition-sha256=fe98b7ee704e414f7179e2b31d316c6ffc240553757f1ecb133867c385ebbdaa; exit=0; EXPECT=matched; output-sha256=48630b7361dd44ee870917b12c3d19b9d7bdea738aaca16bb04d4cab83b772d2; output-bytes=8; shell=C:\WINDOWS\system32\cmd.exe; cwd=C:\Users\Sunay Hegde\Desktop\Internship\Task1; path=4ee3eeb7a46c/45 entries
