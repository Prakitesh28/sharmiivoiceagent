# Shramii Home Appliance Repair — Appointment & Rescheduling Policies

## Confirmation Policy
- Shramii calls customers one day prior to their scheduled repair visit to confirm availability so technicians do not arrive at locked or unready homes.
- Customers can press `1` to confirm, `2` to cancel, or `3` to reschedule, or respond naturally in English, Hindi, or Hinglish.
- An adult (18+) must be present at the service address during the scheduled slot.

## Rescheduling Policy
- Customers may reschedule to any open technician slot within the next 7 days at no rescheduling fee if requested during the confirmation call.
- Available daily slot start times are **10:00 AM**, **12:00 PM**, **2:00 PM**, **4:00 PM**, and **6:00 PM** IST.
- Each slot holds only one active visit per technician; if a requested slot is full, the system preserves the customer's existing booking and offers open alternative slots.
- Rescheduling is atomic: the original booking is never released unless the new slot is successfully locked.

## Cancellation & Waitlist Policy
- Customers may cancel a pending or confirmed visit during the confirmation call without any cancellation penalty before technician dispatch.
- When a tomorrow visit is cancelled, the freed slot becomes available for automatic promotion of the next eligible customer on the waiting list.

## Do-Not-Call (DND) & Opt-Out Policy
- If a customer says "Do not call me again" or asks to stop receiving calls, the system immediately sets `opted_out = true` on their customer record, stops automated outreach, and logs the reason for human follow-up if needed.
