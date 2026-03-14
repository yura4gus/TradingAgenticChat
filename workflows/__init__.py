"""Workflow layer — multi-step orchestration for heavy scenarios.

Each workflow coordinates activities, pipeline runs, progress emission,
and session updates for a specific scenario.

Modules:
  - dashboard_workflow   — progressive dashboard widget streaming
  - analysis_workflow    — snapshot building and quick research
  - trade_plan_workflow  — trade plan generation with agent + setup storage
  - rebalance_workflow   — portfolio analysis + rebalance suggestions
  - compare_workflow     — side-by-side asset comparison
"""
