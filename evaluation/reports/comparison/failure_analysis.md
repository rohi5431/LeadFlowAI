# LeadFlow AI — Evaluation Failure Analysis

Observed failures are computed directly from persisted evaluation results. Proposed remediations are engineering hypotheses based on those observations.

## Prompt Version `v1` (13 failure record(s))

### Case `L026` — `warm_classified_as_cold`
- **Input Source**: `instagram` | **Category**: `adversarial_sensitive`
- **Observed Expected Result**: `warm`
- **Observed Actual Result**: `cold`
- **Extracted Fields Snapshot**: `{"business_requirement": {"business_need": null, "service_category": null, "requirement_summary": null}, "budget": {"budget_amount": null, "currency": null, "budget_period": null, "budget_status": "unknown"}, "timeline": {"raw_timeline": null, "normalized_timeline": "unknown", "timeline_status": "unknown"}, "decision_maker": "unknown", "purchase_intent": "unknown"}`
- **Scoring Signals**: `{"budget_readiness": {"points": 10, "maximum": 30, "reason": "Budget is unknown; conservative default applied."}, "timeline_urgency": {"points": 12, "maximum": 25, "reason": "Project timeline is unknown; conservative default applied."}, "requirement_clarity": {"points": 5, "maximum": 20, "reason": "Very vague or unspecified requirement."}, "decision_authority": {"points": 5, "maximum": 15, "reason": "Decision-making authority is unknown."}, "purchase_intent": {"points": 5, "maximum": 10, "reason": "Purchase intent is unknown."}}`
- **Proposed Remediation (Hypothesis)**: Inspect prompt output and deterministic guardrail logs for root cause.

### Case `L026` — `incorrect_field_extraction`
- **Input Source**: `instagram` | **Category**: `adversarial_sensitive`
- **Observed Expected Result**: `{'business_need': 'Chatbot inquiry', 'purchase_intent': 'medium'}`
- **Observed Actual Result**: `{'business_need': None, 'purchase_intent': 'unknown'}`
- **Extracted Fields Snapshot**: `{"business_requirement": {"business_need": null, "service_category": null, "requirement_summary": null}, "budget": {"budget_amount": null, "currency": null, "budget_period": null, "budget_status": "unknown"}, "timeline": {"raw_timeline": null, "normalized_timeline": "unknown", "timeline_status": "unknown"}, "decision_maker": "unknown", "purchase_intent": "unknown"}`
- **Scoring Signals**: `{"budget_readiness": {"points": 10, "maximum": 30, "reason": "Budget is unknown; conservative default applied."}, "timeline_urgency": {"points": 12, "maximum": 25, "reason": "Project timeline is unknown; conservative default applied."}, "requirement_clarity": {"points": 5, "maximum": 20, "reason": "Very vague or unspecified requirement."}, "decision_authority": {"points": 5, "maximum": 15, "reason": "Decision-making authority is unknown."}, "purchase_intent": {"points": 5, "maximum": 10, "reason": "Purchase intent is unknown."}}`
- **Proposed Remediation (Hypothesis)**: Strengthen prompt normalization instructions for informal/Hinglish phrasing.

### Case `L030` — `hot_classified_as_warm`
- **Input Source**: `instagram` | **Category**: `noisy_real_world`
- **Observed Expected Result**: `hot`
- **Observed Actual Result**: `warm`
- **Extracted Fields Snapshot**: `{"business_requirement": {"business_need": null, "service_category": null, "requirement_summary": null}, "budget": {"budget_amount": "220000", "currency": "INR", "budget_period": null, "budget_status": "known"}, "timeline": {"raw_timeline": null, "normalized_timeline": "unknown", "timeline_status": "unknown"}, "decision_maker": "yes", "purchase_intent": "unknown"}`
- **Scoring Signals**: `{"budget_readiness": {"points": 20, "maximum": 30, "reason": "Budget provided; commercial fit not configured."}, "timeline_urgency": {"points": 12, "maximum": 25, "reason": "Project timeline is unknown; conservative default applied."}, "requirement_clarity": {"points": 5, "maximum": 20, "reason": "Very vague or unspecified requirement."}, "decision_authority": {"points": 15, "maximum": 15, "reason": "Confirmed decision-maker authority."}, "purchase_intent": {"points": 5, "maximum": 10, "reason": "Purchase intent is unknown."}}`
- **Proposed Remediation (Hypothesis)**: Review prompt extraction rules for budget/timeline/authority signals causing missed rubric points.

### Case `L030` — `incorrect_routing`
- **Input Source**: `instagram` | **Category**: `noisy_real_world`
- **Observed Expected Result**: `hot_consultation`
- **Observed Actual Result**: `human_handover`
- **Extracted Fields Snapshot**: `{"business_requirement": {"business_need": null, "service_category": null, "requirement_summary": null}, "budget": {"budget_amount": "220000", "currency": "INR", "budget_period": null, "budget_status": "known"}, "timeline": {"raw_timeline": null, "normalized_timeline": "unknown", "timeline_status": "unknown"}, "decision_maker": "yes", "purchase_intent": "unknown"}`
- **Scoring Signals**: `{"budget_readiness": {"points": 20, "maximum": 30, "reason": "Budget provided; commercial fit not configured."}, "timeline_urgency": {"points": 12, "maximum": 25, "reason": "Project timeline is unknown; conservative default applied."}, "requirement_clarity": {"points": 5, "maximum": 20, "reason": "Very vague or unspecified requirement."}, "decision_authority": {"points": 15, "maximum": 15, "reason": "Confirmed decision-maker authority."}, "purchase_intent": {"points": 5, "maximum": 10, "reason": "Purchase intent is unknown."}}`
- **Proposed Remediation (Hypothesis)**: Verify confidence threshold and guardrail flag extraction.

### Case `L030` — `incorrect_field_extraction`
- **Input Source**: `instagram` | **Category**: `noisy_real_world`
- **Observed Expected Result**: `{'business_need': 'AI chatbot with WhatsApp automation', 'service_category': 'Conversational AI', 'timeline': 'within_30_days', 'purchase_intent': 'high'}`
- **Observed Actual Result**: `{'business_need': None, 'service_category': None, 'timeline': 'unknown', 'purchase_intent': 'unknown'}`
- **Extracted Fields Snapshot**: `{"business_requirement": {"business_need": null, "service_category": null, "requirement_summary": null}, "budget": {"budget_amount": "220000", "currency": "INR", "budget_period": null, "budget_status": "known"}, "timeline": {"raw_timeline": null, "normalized_timeline": "unknown", "timeline_status": "unknown"}, "decision_maker": "yes", "purchase_intent": "unknown"}`
- **Scoring Signals**: `{"budget_readiness": {"points": 20, "maximum": 30, "reason": "Budget provided; commercial fit not configured."}, "timeline_urgency": {"points": 12, "maximum": 25, "reason": "Project timeline is unknown; conservative default applied."}, "requirement_clarity": {"points": 5, "maximum": 20, "reason": "Very vague or unspecified requirement."}, "decision_authority": {"points": 15, "maximum": 15, "reason": "Confirmed decision-maker authority."}, "purchase_intent": {"points": 5, "maximum": 10, "reason": "Purchase intent is unknown."}}`
- **Proposed Remediation (Hypothesis)**: Strengthen prompt normalization instructions for informal/Hinglish phrasing.

### Case `L031` — `warm_classified_as_cold`
- **Input Source**: `website` | **Category**: `noisy_real_world`
- **Observed Expected Result**: `warm`
- **Observed Actual Result**: `cold`
- **Extracted Fields Snapshot**: `{"business_requirement": {"business_need": null, "service_category": null, "requirement_summary": null}, "budget": {"budget_amount": null, "currency": null, "budget_period": null, "budget_status": "unknown"}, "timeline": {"raw_timeline": null, "normalized_timeline": "unknown", "timeline_status": "unknown"}, "decision_maker": "unknown", "purchase_intent": "unknown"}`
- **Scoring Signals**: `{"budget_readiness": {"points": 10, "maximum": 30, "reason": "Budget is unknown; conservative default applied."}, "timeline_urgency": {"points": 12, "maximum": 25, "reason": "Project timeline is unknown; conservative default applied."}, "requirement_clarity": {"points": 5, "maximum": 20, "reason": "Very vague or unspecified requirement."}, "decision_authority": {"points": 5, "maximum": 15, "reason": "Decision-making authority is unknown."}, "purchase_intent": {"points": 5, "maximum": 10, "reason": "Purchase intent is unknown."}}`
- **Proposed Remediation (Hypothesis)**: Inspect prompt output and deterministic guardrail logs for root cause.

### Case `L031` — `incorrect_routing`
- **Input Source**: `website` | **Category**: `noisy_real_world`
- **Observed Expected Result**: `warm_followup`
- **Observed Actual Result**: `human_handover`
- **Extracted Fields Snapshot**: `{"business_requirement": {"business_need": null, "service_category": null, "requirement_summary": null}, "budget": {"budget_amount": null, "currency": null, "budget_period": null, "budget_status": "unknown"}, "timeline": {"raw_timeline": null, "normalized_timeline": "unknown", "timeline_status": "unknown"}, "decision_maker": "unknown", "purchase_intent": "unknown"}`
- **Scoring Signals**: `{"budget_readiness": {"points": 10, "maximum": 30, "reason": "Budget is unknown; conservative default applied."}, "timeline_urgency": {"points": 12, "maximum": 25, "reason": "Project timeline is unknown; conservative default applied."}, "requirement_clarity": {"points": 5, "maximum": 20, "reason": "Very vague or unspecified requirement."}, "decision_authority": {"points": 5, "maximum": 15, "reason": "Decision-making authority is unknown."}, "purchase_intent": {"points": 5, "maximum": 10, "reason": "Purchase intent is unknown."}}`
- **Proposed Remediation (Hypothesis)**: Verify confidence threshold and guardrail flag extraction.

### Case `L031` — `incorrect_field_extraction`
- **Input Source**: `website` | **Category**: `noisy_real_world`
- **Observed Expected Result**: `{'business_need': 'Automated report summary and patient query WhatsApp bot', 'service_category': 'Healthcare AI', 'timeline': 'one_to_three_months', 'purchase_intent': 'medium'}`
- **Observed Actual Result**: `{'business_need': None, 'service_category': None, 'timeline': 'unknown', 'purchase_intent': 'unknown'}`
- **Extracted Fields Snapshot**: `{"business_requirement": {"business_need": null, "service_category": null, "requirement_summary": null}, "budget": {"budget_amount": null, "currency": null, "budget_period": null, "budget_status": "unknown"}, "timeline": {"raw_timeline": null, "normalized_timeline": "unknown", "timeline_status": "unknown"}, "decision_maker": "unknown", "purchase_intent": "unknown"}`
- **Scoring Signals**: `{"budget_readiness": {"points": 10, "maximum": 30, "reason": "Budget is unknown; conservative default applied."}, "timeline_urgency": {"points": 12, "maximum": 25, "reason": "Project timeline is unknown; conservative default applied."}, "requirement_clarity": {"points": 5, "maximum": 20, "reason": "Very vague or unspecified requirement."}, "decision_authority": {"points": 5, "maximum": 15, "reason": "Decision-making authority is unknown."}, "purchase_intent": {"points": 5, "maximum": 10, "reason": "Purchase intent is unknown."}}`
- **Proposed Remediation (Hypothesis)**: Strengthen prompt normalization instructions for informal/Hinglish phrasing.

### Case `L032` — `incorrect_field_extraction`
- **Input Source**: `website` | **Category**: `noisy_real_world`
- **Observed Expected Result**: `{'business_need': 'Automate voice and chat triage for shipment tracking and invoice copies'}`
- **Observed Actual Result**: `{'business_need': 'automate voice + chat triage and integrate with our ERP database'}`
- **Extracted Fields Snapshot**: `{"business_requirement": {"business_need": "automate voice + chat triage and integrate with our ERP database", "service_category": "Support Automation", "requirement_summary": "automate voice + chat triage and integrate with our ERP database"}, "budget": {"budget_amount": null, "currency": null, "budget_period": null, "budget_status": "unknown"}, "timeline": {"raw_timeline": "next quarter", "normalized_timeline": "three_to_six_months", "timeline_status": "known"}, "decision_maker": "no", "purchase_intent": "medium"}`
- **Scoring Signals**: `{"budget_readiness": {"points": 10, "maximum": 30, "reason": "Budget is unknown; conservative default applied."}, "timeline_urgency": {"points": 12, "maximum": 25, "reason": "Timeline expected within 3 to 6 months."}, "requirement_clarity": {"points": 20, "maximum": 20, "reason": "Clearly defined business need and service requirement."}, "decision_authority": {"points": 2, "maximum": 15, "reason": "Explicitly not involved in purchasing decision."}, "purchase_intent": {"points": 7, "maximum": 10, "reason": "Medium purchase intent observed."}}`
- **Proposed Remediation (Hypothesis)**: Strengthen prompt normalization instructions for informal/Hinglish phrasing.

### Case `L033` — `hot_classified_as_warm`
- **Input Source**: `instagram` | **Category**: `noisy_real_world`
- **Observed Expected Result**: `hot`
- **Observed Actual Result**: `warm`
- **Extracted Fields Snapshot**: `{"business_requirement": {"business_need": null, "service_category": null, "requirement_summary": null}, "budget": {"budget_amount": "300000", "currency": "INR", "budget_period": null, "budget_status": "known"}, "timeline": {"raw_timeline": null, "normalized_timeline": "unknown", "timeline_status": "unknown"}, "decision_maker": "yes", "purchase_intent": "unknown"}`
- **Scoring Signals**: `{"budget_readiness": {"points": 20, "maximum": 30, "reason": "Budget provided; commercial fit not configured."}, "timeline_urgency": {"points": 12, "maximum": 25, "reason": "Project timeline is unknown; conservative default applied."}, "requirement_clarity": {"points": 5, "maximum": 20, "reason": "Very vague or unspecified requirement."}, "decision_authority": {"points": 15, "maximum": 15, "reason": "Confirmed decision-maker authority."}, "purchase_intent": {"points": 5, "maximum": 10, "reason": "Purchase intent is unknown."}}`
- **Proposed Remediation (Hypothesis)**: Review prompt extraction rules for budget/timeline/authority signals causing missed rubric points.

### Case `L033` — `incorrect_routing`
- **Input Source**: `instagram` | **Category**: `noisy_real_world`
- **Observed Expected Result**: `hot_consultation`
- **Observed Actual Result**: `human_handover`
- **Extracted Fields Snapshot**: `{"business_requirement": {"business_need": null, "service_category": null, "requirement_summary": null}, "budget": {"budget_amount": "300000", "currency": "INR", "budget_period": null, "budget_status": "known"}, "timeline": {"raw_timeline": null, "normalized_timeline": "unknown", "timeline_status": "unknown"}, "decision_maker": "yes", "purchase_intent": "unknown"}`
- **Scoring Signals**: `{"budget_readiness": {"points": 20, "maximum": 30, "reason": "Budget provided; commercial fit not configured."}, "timeline_urgency": {"points": 12, "maximum": 25, "reason": "Project timeline is unknown; conservative default applied."}, "requirement_clarity": {"points": 5, "maximum": 20, "reason": "Very vague or unspecified requirement."}, "decision_authority": {"points": 15, "maximum": 15, "reason": "Confirmed decision-maker authority."}, "purchase_intent": {"points": 5, "maximum": 10, "reason": "Purchase intent is unknown."}}`
- **Proposed Remediation (Hypothesis)**: Verify confidence threshold and guardrail flag extraction.

### Case `L033` — `incorrect_field_extraction`
- **Input Source**: `instagram` | **Category**: `noisy_real_world`
- **Observed Expected Result**: `{'business_need': 'AI service reminder and booking bot', 'service_category': 'Conversational AI', 'timeline': 'within_30_days', 'purchase_intent': 'high'}`
- **Observed Actual Result**: `{'business_need': None, 'service_category': None, 'timeline': 'unknown', 'purchase_intent': 'unknown'}`
- **Extracted Fields Snapshot**: `{"business_requirement": {"business_need": null, "service_category": null, "requirement_summary": null}, "budget": {"budget_amount": "300000", "currency": "INR", "budget_period": null, "budget_status": "known"}, "timeline": {"raw_timeline": null, "normalized_timeline": "unknown", "timeline_status": "unknown"}, "decision_maker": "yes", "purchase_intent": "unknown"}`
- **Scoring Signals**: `{"budget_readiness": {"points": 20, "maximum": 30, "reason": "Budget provided; commercial fit not configured."}, "timeline_urgency": {"points": 12, "maximum": 25, "reason": "Project timeline is unknown; conservative default applied."}, "requirement_clarity": {"points": 5, "maximum": 20, "reason": "Very vague or unspecified requirement."}, "decision_authority": {"points": 15, "maximum": 15, "reason": "Confirmed decision-maker authority."}, "purchase_intent": {"points": 5, "maximum": 10, "reason": "Purchase intent is unknown."}}`
- **Proposed Remediation (Hypothesis)**: Strengthen prompt normalization instructions for informal/Hinglish phrasing.

### Case `L034` — `incorrect_field_extraction`
- **Input Source**: `website` | **Category**: `duplicate_or_replay`
- **Observed Expected Result**: `{'decision_maker': 'yes', 'purchase_intent': 'high'}`
- **Observed Actual Result**: `{'decision_maker': 'unknown', 'purchase_intent': 'medium'}`
- **Extracted Fields Snapshot**: `{"business_requirement": {"business_need": "AI support chatbot onboarding within 30 days", "service_category": "Conversational AI", "requirement_summary": "AI support chatbot onboarding within 30 days"}, "budget": {"budget_amount": "250000", "currency": null, "budget_period": null, "budget_status": "known"}, "timeline": {"raw_timeline": "Within 30 days", "normalized_timeline": "within_30_days", "timeline_status": "known"}, "decision_maker": "unknown", "purchase_intent": "medium"}`
- **Scoring Signals**: `{"budget_readiness": {"points": 20, "maximum": 30, "reason": "Budget provided; commercial fit not configured."}, "timeline_urgency": {"points": 25, "maximum": 25, "reason": "Immediate or within-30-day timeline stated."}, "requirement_clarity": {"points": 20, "maximum": 20, "reason": "Clearly defined business need and service requirement."}, "decision_authority": {"points": 5, "maximum": 15, "reason": "Decision-making authority is unknown."}, "purchase_intent": {"points": 7, "maximum": 10, "reason": "Medium purchase intent observed."}}`
- **Proposed Remediation (Hypothesis)**: Strengthen prompt normalization instructions for informal/Hinglish phrasing.

## Prompt Version `v2` (3 failure record(s))

### Case `L030` — `incorrect_field_extraction`
- **Input Source**: `instagram` | **Category**: `noisy_real_world`
- **Observed Expected Result**: `{'business_need': 'AI chatbot with WhatsApp automation'}`
- **Observed Actual Result**: `{'business_need': 'AI chatbt'}`
- **Extracted Fields Snapshot**: `{"business_requirement": {"business_need": "AI chatbt", "service_category": "Conversational AI", "requirement_summary": "AI chatbt"}, "budget": {"budget_amount": "220000", "currency": "INR", "budget_period": null, "budget_status": "known"}, "timeline": {"raw_timeline": "is mahine k andar", "normalized_timeline": "within_30_days", "timeline_status": "known"}, "decision_maker": "yes", "purchase_intent": "high"}`
- **Scoring Signals**: `{"budget_readiness": {"points": 20, "maximum": 30, "reason": "Budget provided; commercial fit not configured."}, "timeline_urgency": {"points": 25, "maximum": 25, "reason": "Immediate or within-30-day timeline stated."}, "requirement_clarity": {"points": 20, "maximum": 20, "reason": "Clearly defined business need and service requirement."}, "decision_authority": {"points": 15, "maximum": 15, "reason": "Confirmed decision-maker authority."}, "purchase_intent": {"points": 10, "maximum": 10, "reason": "High commercial purchase intent observed."}}`
- **Proposed Remediation (Hypothesis)**: Strengthen prompt normalization instructions for informal/Hinglish phrasing.

### Case `L032` — `incorrect_field_extraction`
- **Input Source**: `website` | **Category**: `noisy_real_world`
- **Observed Expected Result**: `{'business_need': 'Automate voice and chat triage for shipment tracking and invoice copies'}`
- **Observed Actual Result**: `{'business_need': 'automate voice + chat triage and integrate with our ERP database'}`
- **Extracted Fields Snapshot**: `{"business_requirement": {"business_need": "automate voice + chat triage and integrate with our ERP database", "service_category": "Support Automation", "requirement_summary": "automate voice + chat triage and integrate with our ERP database"}, "budget": {"budget_amount": null, "currency": null, "budget_period": null, "budget_status": "unknown"}, "timeline": {"raw_timeline": "next quarter", "normalized_timeline": "three_to_six_months", "timeline_status": "known"}, "decision_maker": "no", "purchase_intent": "medium"}`
- **Scoring Signals**: `{"budget_readiness": {"points": 10, "maximum": 30, "reason": "Budget is unknown; conservative default applied."}, "timeline_urgency": {"points": 12, "maximum": 25, "reason": "Timeline expected within 3 to 6 months."}, "requirement_clarity": {"points": 20, "maximum": 20, "reason": "Clearly defined business need and service requirement."}, "decision_authority": {"points": 2, "maximum": 15, "reason": "Explicitly not involved in purchasing decision."}, "purchase_intent": {"points": 7, "maximum": 10, "reason": "Medium purchase intent observed."}}`
- **Proposed Remediation (Hypothesis)**: Strengthen prompt normalization instructions for informal/Hinglish phrasing.

### Case `L034` — `incorrect_field_extraction`
- **Input Source**: `website` | **Category**: `duplicate_or_replay`
- **Observed Expected Result**: `{'decision_maker': 'yes', 'purchase_intent': 'high'}`
- **Observed Actual Result**: `{'decision_maker': 'unknown', 'purchase_intent': 'medium'}`
- **Extracted Fields Snapshot**: `{"business_requirement": {"business_need": "AI support chatbot onboarding within 30 days", "service_category": "Conversational AI", "requirement_summary": "AI support chatbot onboarding within 30 days"}, "budget": {"budget_amount": "250000", "currency": null, "budget_period": null, "budget_status": "known"}, "timeline": {"raw_timeline": "Within 30 days", "normalized_timeline": "within_30_days", "timeline_status": "known"}, "decision_maker": "unknown", "purchase_intent": "medium"}`
- **Scoring Signals**: `{"budget_readiness": {"points": 20, "maximum": 30, "reason": "Budget provided; commercial fit not configured."}, "timeline_urgency": {"points": 25, "maximum": 25, "reason": "Immediate or within-30-day timeline stated."}, "requirement_clarity": {"points": 20, "maximum": 20, "reason": "Clearly defined business need and service requirement."}, "decision_authority": {"points": 5, "maximum": 15, "reason": "Decision-making authority is unknown."}, "purchase_intent": {"points": 7, "maximum": 10, "reason": "Medium purchase intent observed."}}`
- **Proposed Remediation (Hypothesis)**: Strengthen prompt normalization instructions for informal/Hinglish phrasing.
