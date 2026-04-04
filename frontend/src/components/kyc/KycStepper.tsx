"use client";

import { CheckCircle2, Circle, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils/cn";
import { KycStatus } from "@/types/investor";

interface Step {
  id: number;
  label: string;
  status: KycStatus;
}

const STEPS: Step[] = [
  { id: 0, label: "Informations personnelles", status: KycStatus.IDENTITY_SUBMITTED },
  { id: 1, label: "Vérification RAVIP", status: KycStatus.RAVIP_VERIFIED },
  { id: 2, label: "Confirmation consulaire", status: KycStatus.CONSULAR_CONFIRMED },
  { id: 3, label: "Compte activé", status: KycStatus.ACTIVE },
];

interface KycStepperProps {
  currentStep: number;
  kycStatus: KycStatus;
}

function getStepState(
  stepIndex: number,
  currentStep: number,
  kycStatus: KycStatus
): "completed" | "active" | "pending" {
  if (kycStatus === KycStatus.ACTIVE) return "completed";
  if (stepIndex < currentStep) return "completed";
  if (stepIndex === currentStep) return "active";
  return "pending";
}

export function KycStepper({ currentStep, kycStatus }: KycStepperProps) {
  return (
    <div className="w-full">
      {/* Desktop stepper */}
      <div className="hidden md:flex items-center justify-between relative">
        {/* Progress line */}
        <div className="absolute top-5 left-0 right-0 h-0.5 bg-border" />
        <div
          className="absolute top-5 left-0 h-0.5 bg-primary transition-all duration-500"
          style={{ width: `${(currentStep / (STEPS.length - 1)) * 100}%` }}
        />

        {STEPS.map((step, index) => {
          const state = getStepState(index, currentStep, kycStatus);

          return (
            <div key={step.id} className="flex flex-col items-center gap-2 relative z-10">
              {/* Step icon */}
              <div
                className={cn(
                  "flex h-10 w-10 items-center justify-center rounded-full border-2 transition-colors",
                  state === "completed"
                    ? "bg-primary border-primary text-primary-foreground"
                    : state === "active"
                    ? "bg-background border-primary text-primary"
                    : "bg-background border-border text-muted-foreground"
                )}
              >
                {state === "completed" ? (
                  <CheckCircle2 className="h-5 w-5" />
                ) : state === "active" ? (
                  <Loader2 className="h-5 w-5 animate-spin" />
                ) : (
                  <Circle className="h-5 w-5" />
                )}
              </div>

              {/* Step label */}
              <span
                className={cn(
                  "text-xs font-medium text-center max-w-[100px]",
                  state === "active" ? "text-primary" : state === "completed" ? "text-foreground" : "text-muted-foreground"
                )}
              >
                {step.label}
              </span>
            </div>
          );
        })}
      </div>

      {/* Mobile stepper */}
      <div className="md:hidden">
        <div className="flex items-center justify-between mb-4">
          <span className="text-sm font-medium text-foreground">
            Étape {currentStep + 1} sur {STEPS.length}
          </span>
          <span className="text-sm text-muted-foreground">{STEPS[currentStep]?.label}</span>
        </div>
        <div className="h-2 bg-muted rounded-full overflow-hidden">
          <div
            className="h-full bg-primary rounded-full transition-all duration-500"
            style={{ width: `${((currentStep + 1) / STEPS.length) * 100}%` }}
          />
        </div>
      </div>
    </div>
  );
}
