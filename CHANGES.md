# Changes

What is new per version, for the owner of a project. An agent shows the part that a project did not have yet.

## 1.6.0

- The Brain updates itself and keeps what the project changed. Switch: `auto_update`.
- The Brain Hub: one page with who works on what, what needs your yes, the code map, knowledge and all settings. Open `Brain/Hub.html`. Switch for opening by itself: `open_hub`.
- New code comes with a test (`guards.tests`, on with the pack `coding`). `brain.py tests --audit` finds code without tests and tests that lost their subject.
- A skill for CI/CD: whether a project needs it, and how.
- A project with a Brain of its own can switch to this one: `install.py adopt`.
