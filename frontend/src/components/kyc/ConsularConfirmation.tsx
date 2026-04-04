"use client";

import { useState, useCallback } from "react";
import { useDropzone } from "react-dropzone";
import { Upload, FileText, CheckCircle2, Loader2, MapPin, Calendar } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent } from "@/components/ui/card";
import { cn } from "@/lib/utils/cn";
import { investorApi } from "@/lib/api/investors";
import { toast } from "sonner";

interface ConsularConfirmationProps {
  onConfirmed: () => void;
}

type Method = "upload" | "in_person";

export function ConsularConfirmation({ onConfirmed }: ConsularConfirmationProps) {
  const [method, setMethod] = useState<Method>("upload");
  const [file, setFile] = useState<File | null>(null);
  const [reference, setReference] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitted, setSubmitted] = useState(false);

  const onDrop = useCallback((acceptedFiles: File[]) => {
    if (acceptedFiles[0]) {
      setFile(acceptedFiles[0]);
    }
  }, []);

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: {
      "application/pdf": [".pdf"],
      "image/jpeg": [".jpg", ".jpeg"],
      "image/png": [".png"],
    },
    maxFiles: 1,
    maxSize: 10 * 1024 * 1024, // 10MB
  });

  async function handleUploadSubmit() {
    if (!file) {
      toast.error("Veuillez sélectionner un fichier");
      return;
    }
    setIsSubmitting(true);
    try {
      await investorApi.uploadConsularCertificate(file, reference || undefined);
      setSubmitted(true);
      toast.success("Certificat téléchargé avec succès");
      onConfirmed();
    } catch {
      toast.error("Erreur lors du téléchargement. Réessayez.");
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleInPersonSubmit() {
    setIsSubmitting(true);
    try {
      await investorApi.submitInPersonAppointment({
        consulateReference: reference || undefined,
      });
      setSubmitted(true);
      toast.success("Demande envoyée. En attente de confirmation consulaire.");
      onConfirmed();
    } catch {
      toast.error("Erreur lors de l'envoi. Réessayez.");
    } finally {
      setIsSubmitting(false);
    }
  }

  if (submitted) {
    return (
      <Card className="border-benin-green/30 bg-benin-green/5">
        <CardContent className="flex flex-col items-center gap-4 p-8 text-center">
          <CheckCircle2 className="h-12 w-12 text-benin-green" />
          <div>
            <h3 className="font-semibold text-foreground mb-1">
              {method === "upload" ? "Certificat soumis" : "Demande enregistrée"}
            </h3>
            <p className="text-sm text-muted-foreground">
              {method === "upload"
                ? "Votre certificat est en cours de vérification par notre équipe."
                : "Votre consulat a été notifié. La confirmation peut prendre 1 à 5 jours ouvrés."}
            </p>
          </div>
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      {/* Method selector */}
      <div className="grid grid-cols-2 gap-3">
        <button
          type="button"
          onClick={() => setMethod("upload")}
          className={cn(
            "flex flex-col items-center gap-2 rounded-lg border-2 p-4 text-center transition-colors",
            method === "upload"
              ? "border-primary bg-primary/5 text-primary"
              : "border-border hover:border-border/80 text-muted-foreground"
          )}
        >
          <Upload className="h-6 w-6" />
          <span className="text-sm font-medium">Télécharger le certificat</span>
          <span className="text-xs opacity-70">PDF ou image</span>
        </button>

        <button
          type="button"
          onClick={() => setMethod("in_person")}
          className={cn(
            "flex flex-col items-center gap-2 rounded-lg border-2 p-4 text-center transition-colors",
            method === "in_person"
              ? "border-primary bg-primary/5 text-primary"
              : "border-border hover:border-border/80 text-muted-foreground"
          )}
        >
          <MapPin className="h-6 w-6" />
          <span className="text-sm font-medium">Confirmation en personne</span>
          <span className="text-xs opacity-70">Au consulat</span>
        </button>
      </div>

      {/* Upload method */}
      {method === "upload" && (
        <div className="space-y-4">
          <div>
            <Label className="mb-2 block">Certificat consulaire</Label>
            <div
              {...getRootProps()}
              className={cn(
                "flex flex-col items-center gap-3 rounded-lg border-2 border-dashed p-8 text-center cursor-pointer transition-colors",
                isDragActive
                  ? "border-primary bg-primary/5"
                  : file
                  ? "border-benin-green/50 bg-benin-green/5"
                  : "border-border hover:border-primary/50 hover:bg-muted/50"
              )}
            >
              <input {...getInputProps()} />
              {file ? (
                <>
                  <FileText className="h-8 w-8 text-benin-green" />
                  <div>
                    <p className="font-medium text-foreground text-sm">{file.name}</p>
                    <p className="text-xs text-muted-foreground mt-1">
                      {(file.size / 1024 / 1024).toFixed(2)} MB
                    </p>
                  </div>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={(e) => { e.stopPropagation(); setFile(null); }}
                  >
                    Changer de fichier
                  </Button>
                </>
              ) : (
                <>
                  <Upload className="h-8 w-8 text-muted-foreground" />
                  <div>
                    <p className="text-sm font-medium text-foreground">
                      {isDragActive ? "Déposez le fichier ici" : "Glissez votre certificat ici"}
                    </p>
                    <p className="text-xs text-muted-foreground mt-1">
                      ou cliquez pour sélectionner (PDF, JPG, PNG — max 10 Mo)
                    </p>
                  </div>
                </>
              )}
            </div>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="reference">Référence consulaire (optionnel)</Label>
            <Input
              id="reference"
              placeholder="Ex: CONS-2024-XXXX"
              value={reference}
              onChange={(e) => setReference(e.target.value)}
            />
          </div>

          <Button
            variant="benin"
            className="w-full"
            onClick={handleUploadSubmit}
            disabled={!file || isSubmitting}
          >
            {isSubmitting ? (
              <>
                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                Téléchargement...
              </>
            ) : (
              "Soumettre le certificat"
            )}
          </Button>
        </div>
      )}

      {/* In-person method */}
      {method === "in_person" && (
        <div className="space-y-4">
          <Card className="border-border bg-muted/20">
            <CardContent className="flex gap-3 p-4">
              <Calendar className="h-5 w-5 text-muted-foreground shrink-0 mt-0.5" />
              <div className="text-sm text-muted-foreground">
                <p className="font-medium text-foreground mb-1">Instructions</p>
                <ol className="space-y-1 list-decimal list-inside">
                  <li>Rendez-vous au consulat du Bénin le plus proche</li>
                  <li>Présentez votre passeport et votre numéro de dossier Financeall</li>
                  <li>Le consulat transmettra votre confirmation directement à notre système</li>
                  <li>La confirmation peut prendre 1 à 5 jours ouvrés</li>
                </ol>
              </div>
            </CardContent>
          </Card>

          <div className="space-y-1.5">
            <Label htmlFor="reference-ip">Référence consulaire (si disponible)</Label>
            <Input
              id="reference-ip"
              placeholder="Ex: RDV-2024-XXXX"
              value={reference}
              onChange={(e) => setReference(e.target.value)}
            />
          </div>

          <Button
            variant="benin"
            className="w-full"
            onClick={handleInPersonSubmit}
            disabled={isSubmitting}
          >
            {isSubmitting ? (
              <>
                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                Envoi en cours...
              </>
            ) : (
              "Confirmer ma démarche consulaire"
            )}
          </Button>
        </div>
      )}
    </div>
  );
}
