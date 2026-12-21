#!/usr/bin/env python3
"""
Database Initialization Script for Family Tree Application

This script:
1. Tests Neo4j connection
2. Creates constraints for data integrity
3. Creates indexes for better performance
4. Optionally creates sample data
"""

import os
import sys

# `python init_db.py --test` sets up the test database instead of production
if '--test' in sys.argv:
    os.environ['APP_ENV'] = 'test'

from neo4j import GraphDatabase
from neo4j.exceptions import ServiceUnavailable, AuthError
from config.config import Config
import logging

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class DatabaseInitializer:
    """Initialize Neo4j database with constraints and indexes"""

    def __init__(self):
        self.driver = None
        self.uri = Config.NEO4J_URI
        self.user = Config.NEO4J_USER
        self.password = Config.NEO4J_PASSWORD

    def connect(self):
        """Test database connection and ensure familytree database exists"""
        logger.info("=" * 60)
        logger.info("FAMILY TREE DATABASE INITIALIZATION")
        logger.info("=" * 60)
        logger.info(f"Connecting to Neo4j at: {self.uri}")
        logger.info(f"Using credentials: {self.user}/{'*' * len(self.password)}")

        try:
            # First connect to system database to check/create familytree database
            self.driver = GraphDatabase.driver(
                self.uri,
                auth=(self.user, self.password)
            )

            logger.info("✓ Successfully connected to Neo4j")

            # Check if familytree database exists
            logger.info("\n" + "=" * 60)
            logger.info("CHECKING DATABASE")
            logger.info("=" * 60)

            if self.ensure_database_exists():
                logger.info(f"✓ Database '{Config.NEO4J_DATABASE}' is ready")
                return True
            else:
                logger.error(f"✗ Failed to setup database '{Config.NEO4J_DATABASE}'")
                return False

        except ServiceUnavailable as e:
            logger.error("✗ Could not connect to Neo4j database")
            logger.error(f"  Error: {str(e)}")
            logger.error("\nPossible solutions:")
            logger.error("  1. Make sure Neo4j is running")
            logger.error("  2. Check the connection URI in backend/.env")
            logger.error("  3. Verify firewall settings")
            return False
        except AuthError as e:
            logger.error("✗ Authentication failed")
            logger.error(f"  Error: {str(e)}")
            logger.error("\nPossible solutions:")
            logger.error("  1. Check username/password in backend/.env")
            logger.error("  2. Verify Neo4j credentials")
            return False
        except Exception as e:
            logger.error(f"✗ Unexpected error: {str(e)}")
            import traceback
            traceback.print_exc()
            return False

    def ensure_database_exists(self):
        """Check if familytree database exists, create if not"""
        try:
            with self.driver.session(database="system") as session:
                # Check if database exists
                result = session.run("SHOW DATABASES")
                databases = [record["name"] for record in result]

                if Config.NEO4J_DATABASE in databases:
                    logger.info(f"  Database '{Config.NEO4J_DATABASE}' already exists")

                    # Check database status
                    status_result = session.run(
                        f"SHOW DATABASE `{Config.NEO4J_DATABASE}` YIELD name, currentStatus"
                    )
                    status_record = status_result.single()

                    if status_record and status_record["currentStatus"] == "online":
                        logger.info(f"  Database '{Config.NEO4J_DATABASE}' status: ONLINE")
                    else:
                        logger.warning(f"  Database '{Config.NEO4J_DATABASE}' is not online")
                        return False
                else:
                    logger.info(f"  Database '{Config.NEO4J_DATABASE}' not found")
                    logger.info(f"  Creating database '{Config.NEO4J_DATABASE}'...")

                    # Create the database
                    session.run(f"CREATE DATABASE `{Config.NEO4J_DATABASE}` IF NOT EXISTS")
                    logger.info(f"  ✓ Database '{Config.NEO4J_DATABASE}' created successfully")

                    # Wait a moment for database to come online
                    import time
                    time.sleep(2)

                # Test connection to familytree database
                with self.driver.session(database=Config.NEO4J_DATABASE) as test_session:
                    test_session.run("RETURN 1")
                    logger.info(f"  ✓ Successfully connected to '{Config.NEO4J_DATABASE}' database")

                return True

        except Exception as e:
            logger.error(f"  ✗ Error managing database: {str(e)}")

            # Try alternative approach for older Neo4j versions
            try:
                logger.info("  Attempting alternative database setup...")
                with self.driver.session(database=Config.NEO4J_DATABASE) as session:
                    session.run("RETURN 1")
                logger.info(f"  ✓ Using '{Config.NEO4J_DATABASE}' database")
                return True
            except:
                logger.warning("  Note: Using default 'neo4j' database (familytree DB creation requires Neo4j 4.0+)")
                return True  # Fall back to default database

            return False

    def get_existing_constraints(self):
        """Get list of existing constraints"""
        with self.driver.session(database=Config.NEO4J_DATABASE) as session:
            try:
                result = session.run("SHOW CONSTRAINTS")
                existing = {}
                for record in result:
                    # Extract label and property from constraint
                    name = record.get('name', '')
                    if 'person_id' in name.lower():
                        existing['Person.id'] = True
                    elif 'user_id' in name.lower():
                        existing['User.id'] = True
                    elif 'user_email' in name.lower():
                        existing['User.email'] = True
                    elif 'claim_id' in name.lower():
                        existing['ParentClaim.id'] = True
                return existing
            except Exception:
                return {}

    def create_constraints(self):
        """Create uniqueness constraints for nodes"""
        logger.info("\n" + "=" * 60)
        logger.info("CHECKING/CREATING CONSTRAINTS")
        logger.info("=" * 60)

        # Check existing constraints first
        existing = self.get_existing_constraints()

        if existing:
            logger.info(f"Found {len(existing)} existing constraint(s)")

        constraints = [
            ("Person", "id", "CREATE CONSTRAINT person_id_unique IF NOT EXISTS FOR (p:Person) REQUIRE p.id IS UNIQUE"),
            ("User", "id", "CREATE CONSTRAINT user_id_unique IF NOT EXISTS FOR (u:User) REQUIRE u.id IS UNIQUE"),
            ("User", "email", "CREATE CONSTRAINT user_email_unique IF NOT EXISTS FOR (u:User) REQUIRE u.email IS UNIQUE"),
            ("ParentClaim", "id", "CREATE CONSTRAINT claim_id_unique IF NOT EXISTS FOR (c:ParentClaim) REQUIRE c.id IS UNIQUE"),
        ]

        with self.driver.session(database=Config.NEO4J_DATABASE) as session:
            for label, property, query in constraints:
                constraint_key = f"{label}.{property}"

                if constraint_key in existing:
                    logger.info(f"  ✓ Constraint exists: {label}.{property} (unique)")
                    continue

                try:
                    session.run(query)
                    logger.info(f"  ✓ Created constraint: {label}.{property} (unique)")
                except Exception as e:
                    if "EquivalentSchemaRuleAlreadyExists" in str(e) or "already exists" in str(e):
                        logger.info(f"  ✓ Constraint exists: {label}.{property}")
                    else:
                        logger.warning(f"  ⚠ Warning creating constraint {label}.{property}: {str(e)}")

    def get_existing_indexes(self):
        """Get list of existing indexes"""
        with self.driver.session(database=Config.NEO4J_DATABASE) as session:
            try:
                result = session.run("SHOW INDEXES")
                existing = set()
                for record in result:
                    name = record.get('name', '')
                    # Track index names
                    if 'person_firstname' in name.lower():
                        existing.add('Person.firstName')
                    elif 'person_lastname' in name.lower():
                        existing.add('Person.lastName')
                    elif 'person_birthday' in name.lower():
                        existing.add('Person.birthday')
                    elif 'person_claimedby' in name.lower():
                        existing.add('Person.claimedBy')
                    elif 'person_isprivate' in name.lower():
                        existing.add('Person.isPrivate')
                    elif 'user_email' in name.lower():
                        existing.add('User.email')
                    elif 'claim_status' in name.lower():
                        existing.add('ParentClaim.status')
                    elif 'claim_targetid' in name.lower():
                        existing.add('ParentClaim.targetId')
                return existing
            except Exception:
                return set()

    def create_indexes(self):
        """Create indexes for better query performance"""
        logger.info("\n" + "=" * 60)
        logger.info("CHECKING/CREATING INDEXES")
        logger.info("=" * 60)

        # Check existing indexes first
        existing = self.get_existing_indexes()

        if existing:
            logger.info(f"Found {len(existing)} existing index(es)")

        indexes = [
            ("Person", "firstName", "CREATE INDEX person_firstName IF NOT EXISTS FOR (p:Person) ON (p.firstName)"),
            ("Person", "lastName", "CREATE INDEX person_lastName IF NOT EXISTS FOR (p:Person) ON (p.lastName)"),
            ("Person", "birthday", "CREATE INDEX person_birthday IF NOT EXISTS FOR (p:Person) ON (p.birthday)"),
            ("Person", "claimedBy", "CREATE INDEX person_claimedBy IF NOT EXISTS FOR (p:Person) ON (p.claimedBy)"),
            ("Person", "isPrivate", "CREATE INDEX person_isPrivate IF NOT EXISTS FOR (p:Person) ON (p.isPrivate)"),
            ("User", "email", "CREATE INDEX user_email IF NOT EXISTS FOR (u:User) ON (u.email)"),
            ("ParentClaim", "status", "CREATE INDEX claim_status IF NOT EXISTS FOR (c:ParentClaim) ON (c.status)"),
            ("ParentClaim", "targetId", "CREATE INDEX claim_targetId IF NOT EXISTS FOR (c:ParentClaim) ON (c.targetId)"),
        ]

        with self.driver.session(database=Config.NEO4J_DATABASE) as session:
            for label, property, query in indexes:
                index_key = f"{label}.{property}"

                if index_key in existing:
                    logger.info(f"  ✓ Index exists: {label}.{property}")
                    continue

                try:
                    session.run(query)
                    logger.info(f"  ✓ Created index: {label}.{property}")
                except Exception as e:
                    if "EquivalentSchemaRuleAlreadyExists" in str(e) or "already exists" in str(e):
                        logger.info(f"  ✓ Index exists: {label}.{property}")
                    else:
                        logger.warning(f"  ⚠ Warning creating index {label}.{property}: {str(e)}")

    def get_database_stats(self):
        """Get current database statistics"""
        logger.info("\n" + "=" * 60)
        logger.info("DATABASE STATISTICS")
        logger.info("=" * 60)

        with self.driver.session(database=Config.NEO4J_DATABASE) as session:
            # Count nodes by label
            for label in ["Person", "User", "ParentClaim"]:
                result = session.run(f"MATCH (n:{label}) RETURN count(n) as count")
                count = result.single()["count"]
                logger.info(f"  {label} nodes: {count}")

            # Count relationships
            result = session.run("MATCH ()-[r]->() RETURN count(r) as count")
            rel_count = result.single()["count"]
            logger.info(f"  Relationships: {rel_count}")

    def check_has_data(self):
        """Check if database already has data"""
        with self.driver.session(database=Config.NEO4J_DATABASE) as session:
            result = session.run("MATCH (p:Person) RETURN count(p) as count")
            count = result.single()["count"]
            return count > 0

    def create_sample_data(self):
        """Create sample family data for testing"""
        logger.info("\n" + "=" * 60)
        logger.info("SAMPLE DATA")
        logger.info("=" * 60)

        # Check if database already has data
        if self.check_has_data():
            logger.info("Database already contains Person nodes")
            logger.info("Skipping sample data creation to avoid duplicates")
            return

        logger.info("Database is empty")
        logger.info("This will create a sample family with:")
        logger.info("  - 2 grandparents")
        logger.info("  - 2 parents")
        logger.info("  - 3 children")

        if not Config.IS_TEST:
            logger.info("  Sample data is only created in the test database (python init_db.py --test)")
            return
        response = input("\nCreate sample data? (y/n): ").strip().lower()

        if response != 'y':
            logger.info("Skipping sample data creation")
            return

        from services.neo4j_service import Neo4jService

        service = Neo4jService()

        try:
            # Create grandparents
            grandfather = service.create_person({
                'firstName': 'John',
                'lastName': 'Smith',
                'birthday': '1940-05-15',
                'gender': 'Male',
                'location': 'New York, NY'
            })

            grandmother = service.create_person({
                'firstName': 'Mary',
                'lastName': 'Smith',
                'birthday': '1942-08-22',
                'gender': 'Female',
                'location': 'New York, NY'
            })

            logger.info(f"✓ Created grandfather: {grandfather.first_name} {grandfather.last_name}")
            logger.info(f"✓ Created grandmother: {grandmother.first_name} {grandmother.last_name}")

            # Create parents
            father = service.create_person({
                'firstName': 'Robert',
                'lastName': 'Smith',
                'birthday': '1965-03-10',
                'gender': 'Male',
                'location': 'Los Angeles, CA',
                'parent1': grandfather.id,
                'parent2': grandmother.id
            })

            mother = service.create_person({
                'firstName': 'Jennifer',
                'lastName': 'Smith',
                'birthday': '1967-11-28',
                'gender': 'Female',
                'location': 'Los Angeles, CA'
            })

            logger.info(f"✓ Created father: {father.first_name} {father.last_name}")
            logger.info(f"✓ Created mother: {mother.first_name} {mother.last_name}")

            # Create children
            child1 = service.create_person({
                'firstName': 'Michael',
                'lastName': 'Smith',
                'birthday': '1990-07-14',
                'gender': 'Male',
                'location': 'San Francisco, CA',
                'parent1': father.id,
                'parent2': mother.id
            })

            child2 = service.create_person({
                'firstName': 'Sarah',
                'lastName': 'Smith',
                'birthday': '1992-12-03',
                'gender': 'Female',
                'location': 'San Francisco, CA',
                'parent1': father.id,
                'parent2': mother.id
            })

            child3 = service.create_person({
                'firstName': 'Emily',
                'lastName': 'Smith',
                'birthday': '1995-04-21',
                'gender': 'Female',
                'location': 'San Francisco, CA',
                'parent1': father.id,
                'parent2': mother.id
            })

            logger.info(f"✓ Created child: {child1.first_name} {child1.last_name}")
            logger.info(f"✓ Created child: {child2.first_name} {child2.last_name}")
            logger.info(f"✓ Created child: {child3.first_name} {child3.last_name}")

            logger.info("\n✓ Sample family created successfully!")

        except Exception as e:
            logger.error(f"✗ Error creating sample data: {str(e)}")
        finally:
            service.close()

    def verify_schema(self):
        """Verify the database schema is properly set up"""
        logger.info("\n" + "=" * 60)
        logger.info("VERIFYING SCHEMA")
        logger.info("=" * 60)

        with self.driver.session(database=Config.NEO4J_DATABASE) as session:
            # List all constraints
            result = session.run("SHOW CONSTRAINTS")
            constraints = list(result)
            logger.info(f"  Total constraints: {len(constraints)}")

            # List all indexes
            result = session.run("SHOW INDEXES")
            indexes = list(result)
            logger.info(f"  Total indexes: {len(indexes)}")

    def close(self):
        """Close database connection"""
        if self.driver:
            self.driver.close()
            logger.info("\n✓ Database connection closed")

    def run(self):
        """Run the complete initialization process"""
        try:
            # Connect to database
            if not self.connect():
                logger.error("\nInitialization failed - could not connect to database")
                return False

            # Create constraints
            self.create_constraints()

            # Create indexes
            self.create_indexes()

            # Verify schema
            self.verify_schema()

            # Get current stats
            self.get_database_stats()

            # Optionally create sample data
            self.create_sample_data()

            # Final stats
            self.get_database_stats()

            logger.info("\n" + "=" * 60)
            logger.info("DATABASE INITIALIZATION COMPLETE")
            logger.info("=" * 60)
            logger.info("✓ Database is ready for use!")
            logger.info("\nYou can now start the backend server:")
            logger.info("  python app.py")
            logger.info("\n")

            return True

        except KeyboardInterrupt:
            logger.info("\n\nInitialization cancelled by user")
            return False
        except Exception as e:
            logger.error(f"\n✗ Initialization failed: {str(e)}")
            import traceback
            traceback.print_exc()
            return False
        finally:
            self.close()


def main():
    """Main entry point"""
    initializer = DatabaseInitializer()
    success = initializer.run()
    sys.exit(0 if success else 1)


if __name__ == '__main__':
    main()
