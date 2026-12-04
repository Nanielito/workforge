# WorkForge skill authoring checklist

- Start from the user's requested files, provider, and workspace. Expand the
  search when the next decision requires more evidence.
- Use one agent by default. Keep each skill self-contained and open optional
  references only for the part of the workflow they support.
- Reuse WorkForge's public commands. Run the smallest check that establishes
  the next decision, then verify the complete requested outcome at handoff.
- Repeat commands after relevant changes or when the user requests a retry.
  Preserve confirmation, credential handling, and provider write boundaries.
- Test a representative task before and after an efficiency change. Compare
  command counts or token usage when available and verify the same outcome.
