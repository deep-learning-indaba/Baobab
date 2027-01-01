import React from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { cn } from "../../../utils/styling/styling";

const LINK = "inline-flex items-center justify-center px-3 py-1.5 rounded-lg text-xs font-semibold border border-border text-muted-foreground hover:bg-slate-50 transition-colors";

/** Preview and Responses links for a form on the new form system. */
export default function FormLinks({ eventKey, formId, className }) {
    const { t } = useTranslation();
    return (
        <span className={cn("inline-flex gap-2", className)}>
            <Link to={`/${eventKey}/forms/${formId}/preview`} className={LINK}>{t('Preview')}</Link>
            <Link to={`/${eventKey}/form-responses/${formId}`} className={LINK}>{t('Responses')}</Link>
        </span>
    );
}
