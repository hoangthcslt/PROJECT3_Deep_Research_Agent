import { Check } from "lucide-react";
import { Icon } from "./Icon";

export interface StepItem {
  id: string;
  label: string;
}

export interface StepperProps {
  steps: readonly StepItem[];
  activeStepId: string;
  isComplete?: boolean;
  isError?: boolean;
  className?: string;
}

export function Stepper({
  steps,
  activeStepId,
  isComplete = false,
  isError = false,
  className = "",
}: StepperProps) {
  const activeIndex = isComplete ? steps.length : steps.findIndex((s) => s.id === activeStepId);

  return (
    <ol className={`mws-stepper ${className}`.trim()} aria-label="Tiến trình khảo sát">
      {steps.map((step, idx) => {
        const completed = isComplete || (activeIndex > idx && activeIndex >= 0);
        const active = !isComplete && step.id === activeStepId;
        const stepClass = [
          "mws-step",
          completed ? "is-completed" : "",
          active ? "is-active" : "",
          active && isError ? "is-error" : "",
        ]
          .filter(Boolean)
          .join(" ");

        return (
          <li
            key={step.id}
            className={stepClass}
            aria-current={active ? "step" : undefined}
          >
            <span className="mws-step-node" aria-hidden="true">
              {completed ? <Icon icon={Check} size={13} strokeWidth={2.2} /> : idx + 1}
            </span>
            <span className="mws-step-label">{step.label}</span>
          </li>
        );
      })}
    </ol>
  );
}
