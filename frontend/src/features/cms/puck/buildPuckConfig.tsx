"use client";

import type { Config, Fields } from "@puckeditor/core";

import { SharedCmsBlockRenderer, type SharedBlockProps } from "@/features/cms/puck/SharedCmsComponents";
import type { CMSPlan, CMSPlanComponentProp } from "@/types/cms";

function mapPropToPuckField(prop: CMSPlanComponentProp) {
  if (prop.puck_field_type === "select" && prop.options && prop.options.length > 0) {
    return {
      type: "select" as const,
      label: prop.name,
      options: prop.options,
    };
  }
  if (prop.puck_field_type === "textarea") {
    return { type: "textarea" as const, label: prop.name };
  }
  if (prop.puck_field_type === "number") {
    return { type: "number" as const, label: prop.name };
  }
  if (prop.puck_field_type === "radio") {
    return {
      type: "radio" as const,
      label: prop.name,
      options: prop.options || [
        { label: "Yes", value: "true" },
        { label: "No", value: "false" },
      ],
    };
  }
  return { type: "text" as const, label: prop.name };
}

/**
 * Dynamically builds a @puckeditor/core Config strictly from the approved CMSPlan components.
 * Locked fields are excluded from editable sidebar controls.
 */
export function buildPuckConfigFromPlan(plan: CMSPlan | null): Config {
  if (!plan || plan.components.length === 0) {
    return {
      components: {
        RichTextSection: {
          fields: {
            heading: { type: "text", label: "heading" },
            body: { type: "textarea", label: "body" },
          },
          defaultProps: { heading: "Section", body: "" },
          render: (props: SharedBlockProps) => (
            <SharedCmsBlockRenderer componentType="RichTextSection" props={props} />
          ),
        },
      },
    };
  }

  const components: Config["components"] = {};
  for (const spec of plan.components) {
    const locked = new Set(spec.locked_fields || []);
    const fields: Fields<Record<string, unknown>> = {};
    for (const prop of spec.props_schema) {
      if (!prop.editable || locked.has(prop.name)) {
        continue;
      }
      fields[prop.name] = mapPropToPuckField(prop);
    }

    components[spec.puck_component_type] = {
      label: spec.name,
      fields,
      defaultProps: spec.default_props,
      render: (props: SharedBlockProps) => (
        <SharedCmsBlockRenderer componentType={spec.puck_component_type} props={props} />
      ),
    };
  }

  return { components };
}
