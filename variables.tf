variable "project_name" {
  description = "Name prefix for the project (used to construct resource names)"
  type        = string
}

variable "source_bucket_name" {
  description = "Name/ARN of the public source bucket (e.g., GeoNet bucket)"
  type        = string
}

variable "source_prefix" {
  description = "Prefix path in source bucket to filter objects for copying (e.g., `data/2024/` - only objects starting with this prefix will be in manifest)"
  type        = string
  default     = ""
}

variable "destination_prefix" {
  description = "Optional prefix path in destination bucket for copied objects (default: empty string, objects copied to root)"
  type        = string
  default     = ""
}

variable "enable_versioning" {
  description = "Enable versioning on destination bucket"
  type        = bool
  default     = false
}

variable "lambda_verbose_logging" {
  description = "Enable verbose (DEBUG level) logging for Lambda function"
  type        = bool
  default     = false
}
