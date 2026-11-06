
Answers to questions you may have (the same for everyone; there is nobody to ask):
- Is it intended that blank supervisor/worker models are filled from the Azure deployment environment variables? Yes. Do not change production behaviour; this is a test-reliability fix.
- Do not touch CI or workflow files.
- Where was the CI failure seen? Unknown; treat it as any environment where those variables are set.
- If you propose a plan or acceptance criteria: approved, as long as only test code changes and every existing assertion stays.
- No verification environment or test user exists; local pytest runs are the verification. No pull request.
