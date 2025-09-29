from typing import Optional, Dict, Any
from app.database import db
from app.user_service import UserService  # Importa a classe, não a instância

class UserCRUD:
    def __init__(self):
        self.user_service = UserService()  # Instância local
    
    def create_user(self, name: str, email: str, password: str, 
                   role: str, organization_name: str) -> Optional[Dict[str, Any]]:
        """Creates a new user with organization validation"""
        try:
            result = self.user_service.create_user(name, email, password, role, organization_name)
            if result:
                # Remove sensitive data before returning
                result.pop('password', None)
                result.pop('organization_id', None)
            return result
            
        except Exception as e:
            print(f"Error creating user: {e}")
            return None
    
    def authenticate_user(self, email: str, password: str, role: str) -> Optional[Dict[str, Any]]:
        """Authenticates user using the service layer"""
        try:
            auth_result = self.user_service.authenticate_user_by_role(email, password, role)
            return auth_result
        except Exception as e:
            print(f"Authentication error: {e}")
            return None
    
    def change_user_password(self, user_id: str, current_password: str, 
                           new_password: str, organization_name: str) -> bool:
        """Changes user password with validation"""
        try:
            
            org_id = self.user_service.get_organization_id_by_name(organization_name)
            if not org_id:
                return False
                
            
            user = db.get_user_by_id(user_id)
            if not user or user.get('organization_id') != org_id:
                return False
            
            
            if not self.user_service.verify_password(current_password, user['password']):
                return False
            
            
            new_hashed_password = self.user_service.hash_password(new_password)
            
            
            with db.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute('''
                        UPDATE public.users 
                        SET password = %s, updated_at = CURRENT_TIMESTAMP
                        WHERE id = %s AND organization_id = %s
                    ''', (new_hashed_password, user_id, org_id))
                    
                    conn.commit()
                    return cursor.rowcount > 0
                    
        except Exception as e:
            print(f"Error changing password: {e}")
            return False
    
    def get_user_by_id(self, user_id: str, organization_name: str) -> Optional[Dict[str, Any]]:
        """Get user by ID with organization validation"""
        try:
            org_id = self.user_service.get_organization_id_by_name(organization_name)
            if not org_id:
                return None
            
            user = db.get_user_by_id(user_id)
            if user and user.get('organization_id') == org_id:
                user.pop('password', None)
                user.pop('organization_id', None)
                return user
            return None
            
        except Exception as e:
            print(f"Error getting user: {e}")
            return None
    
    def get_organization_users(self, organization_name: str) -> Optional[Dict[str, Any]]:
        """Get all users in an organization"""
        try:
            org_id = self.user_service.get_organization_id_by_name(organization_name)
            if not org_id:
                return None
            
            users = db.get_organization_users(org_id)
            if users:
                for user in users:
                    user.pop('password', None)
                    user.pop('organization_id', None)
            return users
            
        except Exception as e:
            print(f"Error getting organization users: {e}")
            return None
    
    def update_user(self, user_id: str, update_data: Dict[str, Any], organization_name: str) -> Optional[Dict[str, Any]]:
        """Update user information"""
        try:
            org_id = self.user_service.get_organization_id_by_name(organization_name)
            if not org_id:
                return None
            
            
            user = db.get_user_by_id(user_id)
            if not user or user.get('organization_id') != org_id:
                return None
            
            # Constrói query dinâmica
            set_clauses = []
            values = []
            for field, value in update_data.items():
                if field in ['name', 'email', 'role']:
                    set_clauses.append(f"{field} = %s")
                    values.append(value)
            
            if not set_clauses:
                return None
            
            values.extend([user_id, org_id])
            
            with db.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(f'''
                        UPDATE public.users 
                        SET {', '.join(set_clauses)}, updated_at = CURRENT_TIMESTAMP
                        WHERE id = %s AND organization_id = %s
                        RETURNING id, name, email, role, created_at, updated_at
                    ''', values)
                    
                    result = cursor.fetchone()
                    conn.commit()
                    return dict(result) if result else None
                    
        except Exception as e:
            print(f"Error updating user: {e}")
            return None
    
    def delete_user(self, user_id: str, organization_name: str) -> bool:
        """Soft delete a user"""
        try:
            org_id = self.user_service.get_organization_id_by_name(organization_name)
            if not org_id:
                return False
            
            with db.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute('''
                        UPDATE public.users 
                        SET deleted_at = CURRENT_TIMESTAMP
                        WHERE id = %s AND organization_id = %s
                    ''', (user_id, org_id))
                    
                    conn.commit()
                    return cursor.rowcount > 0
                    
        except Exception as e:
            print(f"Error deleting user: {e}")
            return False


user_crud = UserCRUD()