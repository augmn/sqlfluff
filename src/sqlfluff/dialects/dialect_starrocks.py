"""The StarRocks dialect.

This dialect extends MySQL grammar with specific StarRocks syntax features.
"""

from sqlfluff.core.dialects import load_raw_dialect
from sqlfluff.core.parser import (
    BaseSegment,
    Bracketed,
    CodeSegment,
    Delimited,
    Matchable,
    MultiStringParser,
    OneOf,
    OptionallyBracketed,
    Ref,
    SegmentGenerator,
    Sequence,
)
from sqlfluff.dialects import dialect_mysql as mysql
from sqlfluff.dialects.dialect_starrocks_keywords import (
    starrocks_reserved_keywords,
    starrocks_unreserved_keywords,
)

mysql_dialect = load_raw_dialect("mysql")
starrocks_dialect = mysql_dialect.copy_as(
    "starrocks",
    formatted_name="StarRocks",
    docstring="""**Default Casing**: ``lowercase``

    **Quotes**: String Literals: ``''``, ``"``,
    Identifiers: |back_quotes|.

    The dialect for `StarRocks <https://www.starrocks.io/>`_.""",
)
starrocks_dialect.update_keywords_set_from_multiline_string(
    "unreserved_keywords", starrocks_unreserved_keywords
)
starrocks_dialect.sets("reserved_keywords").clear()
starrocks_dialect.update_keywords_set_from_multiline_string(
    "reserved_keywords", starrocks_reserved_keywords
)


# Add the engine types set
starrocks_dialect.sets("engine_types").update(
    ["olap", "mysql", "elasticsearch", "hive", "hudi", "iceberg", "jdbc"]
)


starrocks_dialect.add(
    EngineTypeSegment=SegmentGenerator(
        lambda dialect: MultiStringParser(
            dialect.sets("engine_types"),
            CodeSegment,
            type="engine_type",
        )
    ),
    #新增
    PartitionSpecGrammar=Sequence(
        "PARTITION",
        Bracketed(
            Delimited(
                Sequence(
                    Ref("ColumnReferenceSegment"),
                    Sequence(
                        Ref("EqualsSegment"),
                        Ref("LiteralGrammar"),
                        optional=True,
                    ),
                )
            )
        ),
    ),
)


class AlterTableStatementSegment(BaseSegment):
    """An `ALTER TABLE` statement for StarRocks."""
    
    type = "alter_table_statement"
    match_grammar = Sequence(
        "ALTER",
        "TABLE",
        Ref("TableReferenceSegment"),
        OneOf(
            Sequence("ADD", "COLUMN", Ref("ColumnDefinitionSegment")),
            Sequence("DROP", "COLUMN", Ref("ColumnReferenceSegment")),
            Sequence("MODIFY", "COLUMN", Ref("ColumnDefinitionSegment")),
            Sequence("RENAME", "TO", Ref("TableReferenceSegment")),
            Sequence("ADD", "PARTITION", Ref("PartitionSegment")),
            Sequence("DROP", "PARTITION", Ref("ObjectReferenceSegment")),
        )
    )

class CreateMaterializedViewStatementSegment(BaseSegment):
    """A `CREATE MATERIALIZED VIEW` statement for StarRocks."""
    
    type = "create_materialized_view_statement"
    match_grammar = Sequence(
        "CREATE",
        "MATERIALIZED",
        "VIEW",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("TableReferenceSegment"),
        Sequence("AS", Ref("SelectableGrammar")),
        Sequence("PROPERTIES", Bracketed(Delimited(Ref("QuotedLiteralSegment"))), optional=True)
    )
class CreateTableStatementSegment(mysql.CreateTableStatementSegment):
    """A `CREATE TABLE` statement.

    StarRocks-specific version that handles:
    - Different ENGINE types
    - Storage and bucketing options
    - Specific partition syntax
    - Specific table properties
    """

    type = "create_table_statement"
    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        Ref.keyword("EXTERNAL", optional=True),
        Ref.keyword("TEMPORARY", optional=True),
        "TABLE",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("TableReferenceSegment"),
        OneOf(
            # Standard column definitions
            Sequence(
                Bracketed(
                    Delimited(
                        OneOf(
                            Ref("TableConstraintSegment"),
                            Ref("ColumnDefinitionSegment"),
                            Ref("IndexDefinitionSegment"),
                        ),
                    )
                ),
                # StarRocks specific
                Sequence(
                    "ENGINE",
                    Ref("EqualsSegment"),
                    Ref("EngineTypeSegment"),
                    optional=True,
                ),
                # Key type
                Sequence(
                    OneOf(
                        Sequence("AGGREGATE", "KEY"),
                        Sequence("UNIQUE", "KEY"),
                        Sequence("PRIMARY", "KEY"),
                        Sequence("DUPLICATE", "KEY"),
                    ),
                    Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
                    optional=True,
                ),
                Ref("CommentClauseSegment", optional=True),
                # Partitioning
                Ref("PartitionSegment", optional=True),
                # Distribution
                Ref("DistributionSegment", optional=True),
                # Order by
                Sequence(
                    "ORDER",
                    "BY",
                    Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
                    optional=True,
                ),
                Sequence(
                    "PROPERTIES",
                    Bracketed(
                        Delimited(
                            Sequence(
                                Ref("QuotedLiteralSegment"),
                                Ref("EqualsSegment"),
                                Ref("QuotedLiteralSegment"),
                            )
                        )
                    ),
                    optional=True,
                ),
            ),
            # Create table like
            Sequence("LIKE", Ref("TableReferenceSegment")),
            # Create table as
            Sequence(
                Ref.keyword("AS", optional=True),
                OptionallyBracketed(Ref("SelectableGrammar")),
            ),
        ),
    )


class ColumnConstraintSegment(mysql.ColumnConstraintSegment):
    """A column option; each CREATE TABLE column can have 0 or more."""

    match_grammar: Matchable = OneOf(
        mysql.ColumnConstraintSegment.match_grammar,
        Sequence("AS", Ref("ExpressionSegment")),
    )


class PartitionSegment(BaseSegment):
    """A partition segment supporting StarRocks specific syntax.

    Supports three types of partitioning:
    1. Range partitioning (PARTITION BY RANGE)
    2. Expression partitioning using time functions (date_trunc/time_slice)
    3. Expression partitioning using column expressions
    """

    type = "partition_segment"
    match_grammar = Sequence(
        "PARTITION",
        "BY",
        OneOf(
            # Range partitioning
            Sequence(
                "RANGE",
                Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
                OneOf(
                    # Fixed partitions
                    Bracketed(
                        Delimited(
                            Sequence(
                                "PARTITION",
                                Ref("ObjectReferenceSegment"),
                                "VALUES",
                                OneOf(
                                    # LESS THAN syntax
                                    Sequence(
                                        "LESS",
                                        "THAN",
                                        OneOf(
                                            "MAXVALUE",
                                            Bracketed(Delimited(Ref("LiteralGrammar"))),
                                        ),
                                    ),
                                    # Fixed range syntax
                                    Sequence(
                                        Bracketed(
                                            Bracketed(Delimited(Ref("LiteralGrammar"))),
                                            ",",
                                            Bracketed(Delimited(Ref("LiteralGrammar"))),
                                        )
                                    ),
                                ),
                            )
                        )
                    ),
                    # Dynamic partitions
                    Bracketed(
                        Sequence(
                            "START",
                            Bracketed(Ref("QuotedLiteralSegment")),
                            "END",
                            Bracketed(Ref("QuotedLiteralSegment")),
                            "EVERY",
                            Bracketed(
                                OneOf(
                                    Ref("QuotedLiteralSegment"),
                                    Sequence(
                                        "INTERVAL",
                                        Ref("NumericLiteralSegment"),
                                        OneOf("YEAR", "MONTH", "DAY", "HOUR"),
                                    ),
                                )
                            ),
                        )
                    ),
                ),
            ),
            # Expression partitioning - time function expressions
            Ref("FunctionSegment"),
            # Expression partitioning - column expressions
            Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
        ),
    )


class DistributionSegment(BaseSegment):
    """A distribution segment supporting both hash and random distribution."""

    type = "distribution_segment"
    match_grammar = Sequence(
        "DISTRIBUTED",
        "BY",
        OneOf(
            Sequence(
                "HASH",
                Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
                Sequence("BUCKETS", Ref("NumericLiteralSegment"), optional=True),
            ),
            Sequence(
                "RANDOM",
                Sequence("BUCKETS", Ref("NumericLiteralSegment"), optional=True),
            ),
        ),
    )


class IndexDefinitionSegment(BaseSegment):
    """Bitmap index definition specific to StarRocks."""

    type = "index_definition"
    match_grammar = Sequence(
        "INDEX",
        Ref("IndexReferenceSegment"),
        Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
        Sequence("USING", "BITMAP", optional=True),
        Sequence("COMMENT", Ref("QuotedLiteralSegment"), optional=True),
    )


class CreateRoutineLoadStatementSegment(BaseSegment):
    """A `CREATE ROUTINE LOAD` statement for StarRocks."""

    type = "create_routine_load_statement"
    match_grammar = Sequence(
        "CREATE",
        "ROUTINE",
        "LOAD",
        Ref("ObjectReferenceSegment"),  # job_name
        "ON",
        Ref("TableReferenceSegment"),  # table_name
        # Column definitions
        Sequence(
            "COLUMNS",
            Bracketed(
                Delimited(
                    OneOf(
                        Ref("QuotedIdentifierSegment"),
                        Ref("NakedIdentifierSegment"),
                        Sequence(
                            OneOf(
                                Ref("QuotedIdentifierSegment"),
                                Ref("NakedIdentifierSegment"),
                            ),
                            Ref("EqualsSegment"),
                            Ref("ExpressionSegment"),
                        ),
                    )
                )
            ),
            optional=True,
        ),
        # Properties section using dedicated properties segment
        Sequence(
            "PROPERTIES",
            Bracketed(Delimited(Ref("CreateRoutineLoadPropertiesSegment"))),
            optional=True,
        ),
        # Data Source section using dedicated data source properties segment
        "FROM",
        "KAFKA",
        Bracketed(Delimited(Ref("CreateRoutineLoadDataSourcePropertiesSegment"))),
    )


class CreateRoutineLoadPropertiesSegment(BaseSegment):
    """Properties segment for CREATE ROUTINE LOAD statement."""

    type = "routine_load_properties"
    match_grammar = Sequence(
        Ref("QuotedLiteralSegment"), Ref("EqualsSegment"), Ref("QuotedLiteralSegment")
    )


class CreateRoutineLoadDataSourcePropertiesSegment(BaseSegment):
    """Data source properties segment for CREATE ROUTINE LOAD statement."""

    type = "routine_load_data_source_properties"
    match_grammar = Sequence(
        Ref("QuotedLiteralSegment"), Ref("EqualsSegment"), Ref("QuotedLiteralSegment")
    )

class DropTableStatementSegment(BaseSegment):
    """A `DROP TABLE` statement for StarRocks."""
    type = "drop_table_statement"
    match_grammar = Sequence(
        "DROP",
        Ref.keyword("TEMPORARY", optional=True),
        "TABLE",
        Ref("IfExistsGrammar", optional=True),
        Ref("TableReferenceSegment"),
        Sequence("CASCADE", optional=True),
        Sequence("RESTRICT", optional=True),
        Ref.keyword("FORCE", optional=True),
    )


class PauseRoutineLoadStatementSegment(BaseSegment):
    """A `PAUSE ROUTINE LOAD` statement.

    Pauses a running routine load job.
    """

    type = "pause_routine_load_statement"
    match_grammar = Sequence(
        "PAUSE",
        "ROUTINE",
        "LOAD",
        "FOR",
        Ref("ObjectReferenceSegment"),
    )


class ResumeRoutineLoadStatementSegment(BaseSegment):
    """A `RESUME ROUTINE LOAD` statement.

    Resumes a paused routine load job.
    """

    type = "resume_routine_load_statement"
    match_grammar = Sequence(
        "RESUME",
        "ROUTINE",
        "LOAD",
        "FOR",
        Ref("ObjectReferenceSegment"),
    )

class SetStatementSegment(BaseSegment):
    """A `SET` statement for StarRocks."""
    
    type = "set_statement"
    match_grammar = Sequence(
        "SET",
        OneOf(
            Sequence(
                Ref("VariableReferenceSegment"),
                Ref("EqualsSegment"),
                Ref("ExpressionSegment")
            ),
            Sequence(
                "GLOBAL",
                Ref("VariableReferenceSegment"),
                Ref("EqualsSegment"),
                Ref("ExpressionSegment")
            )
        )
    )
"""Grammar for STOP ROUTINE LOAD statement in StarRocks."""

class StopRoutineLoadStatementSegment(BaseSegment):
    """A `STOP ROUTINE LOAD` statement.

    Stops a running routine load job.

    STOP ROUTINE LOAD FOR [db_name.]<job_name>
    """

    type = "stop_routine_load_statement"
    match_grammar = Sequence(
        "STOP",
        "ROUTINE",
        "LOAD",
        "FOR",
        OneOf(
            # db_name.job_name format
            Sequence(
                Ref("DatabaseReferenceSegment"),
                Ref("DotSegment"),
                Ref("ObjectReferenceSegment"),
            ),
            # job_name only format
            Ref("ObjectReferenceSegment"),
        ),
    )


class TruncateTableStatementSegment(BaseSegment):
    """A `TRUNCATE TABLE` statement for StarRocks."""
    
    type = "truncate_table_statement"
    match_grammar = Sequence(
        "TRUNCATE",
        "TABLE",
        Ref("TableReferenceSegment"),
        Sequence("PARTITION", Ref("ObjectReferenceSegment"), optional=True)
    )

class ValuesClauseSegment(BaseSegment):
    """A `VALUES` clause for INSERT statements."""
    
    type = "values_clause"
    match_grammar = Sequence(
        "VALUES",
        Delimited(
            Bracketed(
                Delimited(Ref("ExpressionSegment"))
            )
        )
    )

class InsertStatementSegment(BaseSegment):
    """An `INSERT` statement for StarRocks."""

    type = "insert_statement"
    match_grammar = Sequence(
        "INSERT",
        OneOf(
            Sequence(
                "OVERWRITE",
                OneOf(
                    Sequence(
                        Ref("TableReferenceSegment"),
                        Ref("PartitionSpecGrammar", optional=True),
                        Ref("IfNotExistsGrammar", optional=True),
                        Ref("SelectableGrammar"),
                    ),
                    # Sequence(
                    #     Sequence("LOCAL", optional=True),
                    #     "DIRECTORY",
                    #     Ref("QuotedLiteralSegment"),
                    #     Ref("RowFormatClauseSegment", optional=True),
                    #     Ref("StoredAsGrammar", optional=True),
                    #     Ref("SelectableGrammar"),
                    # ),
                ),
            ),
            Sequence(
                "INTO",
                Ref("TableReferenceSegment"),
                Ref("PartitionSpecGrammar", optional=True),
                OneOf(
                    Ref("SelectableGrammar"),
                    Ref("ValuesClauseSegment"),
                ),
            ),
        ),
    )

class WithClauseSegment(BaseSegment):
    """A `WITH` clause for Common Table Expressions (CTEs)."""
    
    type = "with_clause"
    match_grammar = Sequence(
        "WITH",
        Delimited(
            Sequence(
                Ref("ObjectReferenceSegment"),  # CTE name
                Sequence("AS", Bracketed(Ref("SelectableGrammar"))),  # CTE definition
                Sequence("MATERIALIZED", optional=True)  # Materialized CTE support
            )
        )
    )



class InsertWithStatementSegment(BaseSegment):
    """An `INSERT` statement with `WITH` clause support."""
    
    type = "insert_with_statement"
    match_grammar = Sequence(
        Ref("WithClauseSegment", optional=True),  # WITH clause
        Ref("InsertStatementSegment")  # INSERT statement
    )

# Update StatementSegment to include WITH and INSERT combination
class StatementSegment(mysql.StatementSegment):
    """Overriding StatementSegment to allow for additional segment parsing."""
    
    match_grammar = mysql.StatementSegment.match_grammar.copy(
        insert=[
            Ref("InsertWithStatementSegment"),
            # ... existing inserts ...
        ]
    )

class StatementSegment(mysql.StatementSegment):
    """Overriding StatementSegment to allow for additional segment parsing."""

    match_grammar = mysql.StatementSegment.match_grammar.copy(
        insert=[
            Ref("CreateMaterializedViewStatementSegment"),#新增
            Ref("CreateRoutineLoadStatementSegment"),
            Ref("StopRoutineLoadStatementSegment"),
            Ref("PauseRoutineLoadStatementSegment"),
            Ref("ResumeRoutineLoadStatementSegment"),
            Ref("InsertStatementSegment"),#新增
            Ref("WithClauseSegment"),#新增
            Ref("InsertWithStatementSegment"),#新增
            Ref("AlterTableStatementSegment"),#新增
            Ref("TruncateTableStatementSegment"),#新增
            Ref("SetStatementSegment"),#新增
            Ref("DropTableStatementSegment"),#新增

        ]
    )
